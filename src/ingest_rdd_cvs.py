"""Ingesta de la captura manual de hojas de vida JNE (EPGP vs. JNE) al parquet ONPE.

Lee dos hojas de captura (siempre como texto: los UBIGEO tienen 6 dígitos y ceros a
la izquierda), aplica la regla pre-registrada de calibracion (``>= 27/30`` = ``>= 90 %``
usa EPGP para el ganador; ``<= 26/30`` exige hojas manuales para ganador y 2.º puesto,
sin mezclar fuentes), calcula ``running_var`` con ``compute_running_var`` y actualiza
solo las columnas ``exp_winner``, ``exp_runnerup``, ``edu_winner``, ``edu_runnerup`` y
``running_var`` de ``onpe_district_margins.parquet``.

Uso::

    python3 src/ingest_rdd_cvs.py --dry-run
    python3 src/ingest_rdd_cvs.py            # escribe si la validacion completa pasa
    python3 src/ingest_rdd_cvs.py --allow-partial
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from common import INTERIM, PROCESSED  # noqa: E402
import check_calibration  # noqa: E402
from export_rdd_collection import _gate0_attributes, _normalise_code  # noqa: E402

DEFAULT_CALIBRATION = INTERIM / "rdd_collection" / "calibration_sample_30_winners.csv"
DEFAULT_CAPTURE = INTERIM / "rdd_collection" / "capture_lote1_bw05.csv"
DEFAULT_TARGETS = INTERIM / "rdd_collection" / "targets_lote1_bw05.csv"
ONPE_PATH = INTERIM / "onpe_district_margins.parquet"
MASTER_PATH = PROCESSED / "master_panel.parquet"

CODE_RE = re.compile(r"\d{6}")
TEXT_KEYS = ("ubigeo_inei", "ubigeo_onpe", "mayor_id")
MANUAL_RUNNERUP = ("jne_exp_runnerup_manual", "jne_edu_runnerup_manual")
MANUAL_WINNER = ("jne_exp_winner_manual", "jne_edu_winner_manual")
WRITE_COLUMNS = (
    "exp_winner",
    "exp_runnerup",
    "edu_winner",
    "edu_runnerup",
    "running_var",
)


class IngestError(ValueError):
    """Error de validacion de las hojas de captura."""


def _load_compute_running_var():
    path = SRC / "03_electoral_rdd.py"
    spec = importlib.util.spec_from_file_location("electoral_rdd_phase2", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"No se puede importar {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.compute_running_var


compute_running_var = _load_compute_running_var()


def read_manual_csv(path: Path) -> pd.DataFrame:
    """Leer la hoja de captura como texto puro ("" en vez de NaN)."""
    if not path.is_file():
        raise IngestError(f"No existe la hoja de captura: {path}")
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def validate_codes(frame: pd.DataFrame, source: str) -> list[str]:
    """Validar codigos de 6 digitos numericos y normalizar en sitio."""
    errors: list[str] = []
    for column in ("ubigeo_inei", "ubigeo_onpe"):
        if column not in frame.columns:
            errors.append(f"{source}: falta la columna {column}")
            continue
        raw = frame[column].astype(str).str.strip()
        normal = _normalise_code(raw).fillna("")
        frame[column] = normal
        bad = ~normal.str.fullmatch(CODE_RE)
        for index, value in raw[bad].items():
            errors.append(
                f"{source}: {column} fila {index + 2}={value!r} "
                "no tiene exactamente 6 digitos numericos"
            )
    for column in ("mayor_id",):
        if column in frame.columns:
            frame[column] = frame[column].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
    return errors


def validate_keys(frame: pd.DataFrame, source: str) -> list[str]:
    errors: list[str] = []
    keys = ["anio_eleccion", "ubigeo_inei"]
    dup = frame.duplicated(keys, keep=False)
    if dup.any():
        sample = frame.loc[dup, keys].head(5).to_dict("records")
        errors.append(f"{source}: claves duplicadas (anio_eleccion, ubigeo_inei): {sample}")
    return errors


def contract_errors(capture: pd.DataFrame, targets: pd.DataFrame | None) -> list[str]:
    """La captura debe cubrir exactamente las claves del lote 1 (722)."""
    errors: list[str] = []
    keys = ["anio_eleccion", "ubigeo_inei"]
    if len(capture) != 722:
        errors.append(f"captura: se esperaban 722 filas; tiene {len(capture)}")
    if targets is not None:
        expected = set(zip(targets["anio_eleccion"], targets["ubigeo_inei"]))
        got = set(zip(capture["anio_eleccion"], capture["ubigeo_inei"]))
        if got != expected:
            missing = sorted(expected - got)[:5]
            extra = sorted(got - expected)[:5]
            errors.append(
                f"captura: las claves no coinciden con targets_lote1_bw05.csv; "
                f"faltan {missing}; sobran {extra}"
            )
    return errors


def calibration_rule(calibration_path: Path) -> tuple[str, int, int, float | None, str]:
    """Regla congelada: >= 27/30 (>= 90%) -> EPGP ganador + runnerup manual.

    Devuelve (modo, concordant, evaluated, pct, decision) donde modo es
    "epgp" o "jne_manual" (si < 90%) o "pendiente" si no está evaluado.
    """
    report = check_calibration.check_csv(calibration_path)
    if report.evaluated != 30:
        return (
            "pendiente",
            report.concordant,
            report.evaluated,
            report.concordance_pct,
            f"{report.concordant}/{report.evaluated} evaluados (<30); regla pendiente",
        )
    if report.concordance_pct is not None and report.concordance_pct >= 90.0:
        return "epgp", report.concordant, report.evaluated, report.concordance_pct, report.decision
    return "jne_manual", report.concordant, report.evaluated, report.concordance_pct, report.decision


def _filled(series: pd.Series) -> pd.Series:
    return series.astype(str).str.strip().ne("")


def resolve_missing(master: pd.DataFrame) -> pd.DataFrame:
    """Atributos EPGP del ganador por (anio_eleccion, ubigeo_inei) desde Gate 0."""
    gate0 = _gate0_attributes(master)
    out = gate0[["ubigeo_inei", "anio_eleccion", "A_EXFP", "A_EDUF"]].copy()
    out = out.rename(columns={"A_EXFP": "epgp_exp_winner", "A_EDUF": "epgp_edu_winner"})
    out["ubigeo_inei"] = _normalise_code(out["ubigeo_inei"])
    out["anio_eleccion"] = pd.to_numeric(out["anio_eleccion"], errors="raise").astype(int)
    return out


def build_targets(
    capture: pd.DataFrame,
    mode: str,
    epgp: pd.DataFrame,
    allow_partial: bool,
) -> tuple[pd.DataFrame, list[str]]:
    """Construye exp/edu winner/runnerup para las 722 claves del lote 1."""
    errors: list[str] = []
    capture = capture.copy()
    capture["anio_eleccion"] = pd.to_numeric(capture["anio_eleccion"], errors="raise").astype(int)
    if capture["ubigeo_inei"].duplicated().any():
        pass
    merged = capture.merge(epgp, on=["anio_eleccion", "ubigeo_inei"], how="left", validate="one_to_one")
    if merged["epgp_exp_winner"].isna().any():
        missing = merged.loc[merged["epgp_exp_winner"].isna(), ["anio_eleccion", "ubigeo_inei"]].head(5)
        errors.append(f"EPGP Gate 0 no cubre claves de captura: {missing.to_dict('records')}")

    def _num(column: str) -> pd.Series:
        return pd.to_numeric(
            merged[column].astype(str).str.strip().replace({"": None}), errors="coerce"
        )

    exp_runner = _num("jne_exp_runnerup_manual")
    edu_runner = _num("jne_edu_runnerup_manual")
    exp_winner_manual = _num("jne_exp_winner_manual")
    edu_winner_manual = _num("jne_edu_winner_manual")

    if mode == "epgp":
        exp_winner = pd.to_numeric(merged["epgp_exp_winner"], errors="coerce")
        edu_winner = pd.to_numeric(merged["epgp_edu_winner"], errors="coerce")
        winner_label = "epgp"
    elif mode == "jne_manual":
        exp_winner = exp_winner_manual
        edu_winner = edu_winner_manual
        missing_winner = ~(_filled(merged["jne_exp_winner_manual"]) & _filled(merged["jne_edu_winner_manual"]))
        if missing_winner.any():
            n = int(missing_winner.sum())
            if not allow_partial:
                errors.append(
                    f"calibracion <90% exige jne_exp_winner_manual y jne_edu_winner_manual "
                    f"en las 722 filas (faltan {n}); prohibido mezclar con EPGP"
                )
        winner_label = "jne_manual"
    else:
        errors.append("calibracion pendiente: no se puede elegir fuente (EPGP vs JNE)")
        exp_winner = pd.Series(np.nan, index=merged.index)
        edu_winner = pd.Series(np.nan, index=merged.index)
        winner_label = "pendiente"

    missing_runner = ~(
        _filled(merged["jne_exp_runnerup_manual"]) & _filled(merged["jne_edu_runnerup_manual"])
    )
    runner_label = "jne_manual"
    out = merged[["anio_eleccion", "ubigeo_inei"]].copy()
    out["exp_winner"] = exp_winner.astype(float)
    out["exp_runnerup"] = exp_runner.astype(float)
    out["edu_winner"] = edu_winner.astype(float)
    out["edu_runnerup"] = edu_runner.astype(float)
    out["winner_source"] = winner_label
    out["runnerup_source"] = runner_label
    out["runnerup_missing_manual"] = missing_runner
    return out, errors


def progress(capture: pd.DataFrame, calibration_path: Path) -> tuple[int, int]:
    cal = read_manual_csv(calibration_path)
    cal_filled = int(
        (cal["jne_exp_winner_manual"].str.strip().ne("")
         & cal["jne_edu_winner_manual"].str.strip().ne("")
         & cal["concordancia_egp_jne"].str.strip().ne("")).sum()
    ) if "concordancia_egp_jne" in cal.columns else int(
        (cal["jne_exp_winner_manual"].str.strip().ne("")
         & cal["jne_edu_winner_manual"].str.strip().ne("")
         & cal["concordancia_epgp_jne"].str.strip().ne("")).sum()
    )
    cap_cols = ["jne_exp_winner_manual", "jne_edu_winner_manual",
                "jne_exp_runnerup_manual", "jne_edu_runnerup_manual"]
    cap_filled = int(
        capture[cap_cols].apply(lambda s: s.astype(str).str.strip().ne("")).all(axis=1).sum()
    )
    return cal_filled, cap_filled


def apply_updates(onpe: pd.DataFrame, targets: pd.DataFrame) -> pd.DataFrame:
    """Actualiza solo las 5 columnas exp/edu/running_var; el resto queda intacto."""
    out = onpe.copy()
    key = ["anio_eleccion", "ubigeo_inei"]
    out["ubigeo_inei"] = _normalise_code(out["ubigeo_inei"])
    out["anio_eleccion"] = pd.to_numeric(out["anio_eleccion"], errors="raise").astype(int)
    merged = out.merge(targets, on=key, how="left", validate="one_to_one", suffixes=("", "_new"))
    for column in ("exp_winner", "exp_runnerup", "edu_winner", "edu_runnerup"):
        new_column = f"{column}_new"
        out[column] = merged[new_column].astype(float).values
    out["running_var"] = compute_running_var(
        out["margin_of_victory"], out["exp_winner"], out["exp_runnerup"]
    ).astype(float).values
    if np.isinf(out["running_var"].to_numpy(dtype=float)).any():
        raise IngestError("running_var contiene inf")
    return out


def run(
    calibration: Path = DEFAULT_CALIBRATION,
    capture: Path = DEFAULT_CAPTURE,
    *,
    dry_run: bool = True,
    allow_partial: bool = False,
    onpe_path: Path = ONPE_PATH,
    master_path: Path = MASTER_PATH,
    targets_path: Path = DEFAULT_TARGETS,
    backup: bool = True,
) -> int:
    errors: list[str] = []
    cal_frame = read_manual_csv(calibration)
    cap_frame = read_manual_csv(capture)
    errors += validate_codes(cal_frame, "calibracion")
    errors += validate_codes(cap_frame, "captura")
    errors += validate_keys(cal_frame, "calibracion")
    errors += validate_keys(cap_frame, "captura")
    targets = read_manual_csv(targets_path) if targets_path.is_file() else None
    if targets is not None:
        errors += validate_codes(targets, "targets")
    errors += contract_errors(cap_frame, targets)

    mode, concordant, evaluated, pct, decision = calibration_rule(calibration)
    cal_progress = int(cal_frame["concordancia_epgp_jne"].astype(str).str.strip().ne("").sum())
    cap_cols = ["jne_exp_winner_manual", "jne_edu_winner_manual",
                "jne_exp_runnerup_manual", "jne_edu_runnerup_manual"]
    cap_progress = int(
        cap_frame[cap_cols].apply(lambda s: s.astype(str).str.strip().ne("")).all(axis=1).sum()
    )
    print(f"Calibracion: {cal_progress}/30 filas con concordancia; "
          f"{concordant}/{evaluated} concordantes ({pct if pct is not None else 0:.1f}%)")
    print(f"Regla activa: modo={mode}; {decision}")
    print(f"Captura Lote 1: {cap_progress}/722 filas con los 4 campos manuales completos")
    if errors:
        print("ERRORES de formato:")
        for e in errors:
            print("  -", e)
        return 1

    if cal_progress == 0 and cap_progress == 0:
        print("Hojas vacías: estado inicial (0/30 y 0/722). Nada que ingerir.")
        print("DRY-RUN: no se escribió ningún parquet.")
        return 0

    master = pd.read_parquet(master_path)
    epgp = resolve_missing(master)
    targets_out, target_errors = build_targets(cap_frame, mode, epgp, allow_partial)
    if target_errors:
        print("ERRORES de captura:")
        for e in target_errors:
            print("  -", e)
        if not allow_partial:
            return 1

    filled_rows = int((~targets_out["exp_winner"].isna() & ~targets_out["exp_runnerup"].isna()).sum())
    print(f"Filas del lote 1 con ganador y 2.º asignados: {filled_rows}/722")

    if dry_run or cap_progress == 0:
        print("DRY-RUN: no se escribió ningún parquet.")
        return 0

    onpe = pd.read_parquet(onpe_path)
    updated = apply_updates(onpe, targets_out)
    backup_path = None
    if backup and onpe_path.is_file():
        backup_path = onpe_path.with_name(onpe_path.name + ".bak")
        shutil.copy2(onpe_path, backup_path)
    updated.to_parquet(onpe_path, index=False)
    csv_path = onpe_path.with_suffix(".csv")
    if csv_path.is_file():
        updated.to_csv(csv_path, index=False)
    print(f"Actualizado {onpe_path} ({len(updated)} filas). Respaldo: {backup_path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calibration", type=Path, default=DEFAULT_CALIBRATION)
    parser.add_argument("--capture", type=Path, default=DEFAULT_CAPTURE)
    parser.add_argument("--dry-run", action="store_true", default=False)
    parser.add_argument("--allow-partial", action="store_true", default=False)
    args = parser.parse_args(argv)
    return run(
        args.calibration,
        args.capture,
        dry_run=args.dry_run,
        allow_partial=args.allow_partial,
    )


if __name__ == "__main__":
    raise SystemExit(main())
