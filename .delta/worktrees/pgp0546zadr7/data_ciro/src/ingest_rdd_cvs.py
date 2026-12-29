"""Ingesta auditable de CVs manuales para el RDD municipal.

La decision pre-registrada se toma solo con 30/30 calibraciones evaluadas:
27--30 concordantes usan EPGP para el ganador y JNE para el segundo; 0--26
exigen JNE para ambos, nunca una mezcla. Las hojas vacias activan --dry-run.

Uso::

    python3 src/ingest_rdd_cvs.py --dry-run
    python3 src/ingest_rdd_cvs.py --allow-partial

Solo la ejecucion sin --dry-run puede escribir onpe_district_margins.parquet
(y su CSV homonimo, si existe), despues de crear un respaldo .bak. No escribe
master_panel ni ninguno de los CSV de captura/calibracion.
"""
from __future__ import annotations

import argparse
import importlib.util
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from check_calibration import check_frame, format_report  # noqa: E402
from common import INTERIM, PROCESSED  # noqa: E402
from export_rdd_collection import _gate0_attributes, _normalise_code  # noqa: E402

DEFAULT_CALIBRATION = INTERIM / "rdd_collection" / "calibration_sample_30_winners.csv"
DEFAULT_CAPTURE = INTERIM / "rdd_collection" / "capture_lote1_bw05.csv"
DEFAULT_ONPE = INTERIM / "onpe_district_margins.parquet"
DEFAULT_PANEL = PROCESSED / "master_panel.parquet"
KEY_COLUMNS = ["anio_eleccion", "ubigeo_inei"]
CODE_COLUMNS = ["ubigeo_inei", "ubigeo_onpe"]
CAPTURE_MANUAL_COLUMNS = [
    "jne_exp_runnerup_manual", "jne_edu_runnerup_manual", "jne_djhv_url_runnerup",
    "jne_exp_winner_manual", "jne_edu_winner_manual", "jne_djhv_url_winner",
    "notas_codificacion",
]
RUNNERUP_FIELDS = ["jne_exp_runnerup_manual", "jne_edu_runnerup_manual"]
WINNER_FIELDS = ["jne_exp_winner_manual", "jne_edu_winner_manual"]
UPDATE_COLUMNS = ["exp_winner", "exp_runnerup", "edu_winner", "edu_runnerup", "running_var"]


def _load_compute_running_var():
    """Import the single phase-2 implementation, not a numerical module-name copy."""
    path = ROOT / "src" / "03_electoral_rdd.py"
    spec = importlib.util.spec_from_file_location("ingest_electoral_rdd_phase2", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"No se puede importar {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.compute_running_var


compute_running_var = _load_compute_running_var()


def read_text_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def validate_collection_frame(
    frame: pd.DataFrame,
    *,
    label: str,
    expected_rows: int,
    required_columns: list[str],
) -> pd.DataFrame:
    """Normalise textual keys and enforce the collection contract without coercion loss."""
    missing = sorted(set(required_columns).difference(frame.columns))
    if missing:
        raise ValueError(f"{label}: faltan columnas obligatorias: {missing}")
    out = frame.copy()
    for column in CODE_COLUMNS:
        # Do not turn a malformed five-digit identifier into a different district:
        # zfill is only a presentation rule when the source is already valid.
        raw = out[column].str.strip().str.replace(r"\.0$", "", regex=True)
        invalid = ~raw.str.fullmatch(r"\d{6}")
        out[column] = _normalise_code(raw).fillna("")
        if invalid.any():
            examples = out.loc[invalid, [column]].head(5).to_dict("records")
            raise ValueError(
                f"{label}: {column} debe tener exactamente 6 digitos numericos; {examples}"
            )
    year = out["anio_eleccion"].str.strip()
    invalid_year = ~year.str.fullmatch(r"20(14|18)")
    if invalid_year.any():
        examples = out.loc[invalid_year, "anio_eleccion"].head(5).tolist()
        raise ValueError(f"{label}: anio_eleccion debe ser 2014 o 2018; {examples}")
    out["anio_eleccion"] = year.astype(int)
    if out.duplicated(KEY_COLUMNS).any():
        keys = out.loc[out.duplicated(KEY_COLUMNS, keep=False), KEY_COLUMNS]
        keys = keys.drop_duplicates().astype(str).to_dict("records")
        raise ValueError(f"{label}: claves duplicadas (anio_eleccion, ubigeo_inei): {keys}")
    if len(out) != expected_rows:
        raise ValueError(f"{label}: tiene {len(out)} filas; se esperaban {expected_rows}")
    return out


def load_collections(calibration_path: Path, capture_path: Path) -> tuple[
    pd.DataFrame, pd.DataFrame, object
]:
    calibration = validate_collection_frame(
        read_text_csv(calibration_path), label="Calibracion", expected_rows=30,
        required_columns=[*KEY_COLUMNS, *CODE_COLUMNS[1:], "concordancia_epgp_jne"],
    )
    capture = validate_collection_frame(
        read_text_csv(capture_path), label="Captura", expected_rows=722,
        required_columns=[*KEY_COLUMNS, *CODE_COLUMNS[1:], "margen", *CAPTURE_MANUAL_COLUMNS],
    )
    coverage = calibration["anio_eleccion"].astype(str).value_counts().sort_index().to_dict()
    if coverage != {"2014": 15, "2018": 15}:
        raise ValueError(f"Calibracion: cobertura debe ser 15/15; observada: {coverage}")
    report = check_frame(calibration.copy())
    if report.errors:
        raise ValueError("Calibracion invalida: " + "; ".join(report.errors))
    calibration_keys = set(map(tuple, calibration[KEY_COLUMNS].itertuples(index=False, name=None)))
    capture_keys = set(map(tuple, capture[KEY_COLUMNS].itertuples(index=False, name=None)))
    if not calibration_keys.issubset(capture_keys):
        raise ValueError("Calibracion: hay distritos fuera de las 722 claves de captura")

    # Compare the frozen target keys when available. For explicit temporary fixture
    # paths, only use a targets file supplied beside --capture, never the real default.
    targets_path = capture_path.parent / "targets_lote1_bw05.csv"
    if targets_path.is_file():
        targets = validate_collection_frame(
            read_text_csv(targets_path), label="Targets", expected_rows=722,
            required_columns=[*KEY_COLUMNS, *CODE_COLUMNS[1:]],
        )
        actual = capture_keys
        expected = set(map(tuple, targets[KEY_COLUMNS].itertuples(index=False, name=None)))
        if actual != expected:
            raise ValueError(
                "Captura: las 722 claves no coinciden con targets_lote1_bw05.csv; "
                f"faltan={len(expected - actual)}, sobran={len(actual - expected)}"
            )
    return calibration, capture, report


def sheets_empty(calibration: pd.DataFrame, capture: pd.DataFrame) -> bool:
    calibration_empty = calibration["concordancia_epgp_jne"].str.strip().eq("").all()
    capture_empty = capture[CAPTURE_MANUAL_COLUMNS].apply(
        lambda column: column.str.strip().eq("")
    ).all().all()
    return bool(calibration_empty and capture_empty)


def decision_mode(report: object) -> str:
    if report.evaluated < 30:
        raise ValueError(
            f"Decision no valida: PENDIENTE (evaluados {report.evaluated}/30 < 30); "
            "complete la calibracion antes de escribir"
        )
    return "EPGP_GANADOR_JNE_SEGUNDO" if report.concordant >= 27 else "JNE_GANADOR_Y_SEGUNDO"


def _manual_values(capture: pd.DataFrame, fields: list[str]) -> pd.DataFrame:
    values = capture[fields].copy()
    for column in fields:
        text = values[column].str.strip()
        numeric = pd.to_numeric(text, errors="coerce")
        invalid = text.ne("") & (numeric.isna() | ~np.isfinite(numeric))
        if invalid.any():
            examples = capture.loc[invalid, KEY_COLUMNS].assign(**{column: text[invalid]})
            raise ValueError(
                f"Captura: {column} debe ser numerico finito o vacio; "
                f"{examples.head(5).astype(str).to_dict('records')}"
            )
        values[column] = numeric
    return values


def _validate_margin(capture: pd.DataFrame, onpe: pd.DataFrame) -> pd.Series:
    margin = pd.to_numeric(capture["margen"], errors="coerce")
    onpe_margin = pd.to_numeric(
        onpe.set_index(KEY_COLUMNS).loc[
            pd.MultiIndex.from_frame(capture[KEY_COLUMNS]), "margin_of_victory"
        ], errors="coerce"
    ).reset_index(drop=True)
    if not np.allclose(margin, onpe_margin, rtol=0, atol=1e-12, equal_nan=True):
        raise ValueError("Captura: margen no reproduce margin_of_victory de ONPE")
    return margin.reset_index(drop=True)


def prepare_updates(
    *,
    calibration: pd.DataFrame,
    capture: pd.DataFrame,
    report: object,
    onpe: pd.DataFrame,
    panel: pd.DataFrame,
    allow_partial: bool = False,
) -> tuple[pd.DataFrame, dict[str, object]]:
    """Build the five values per capture key, retaining NaN for a missing/tied contrast."""
    if onpe.duplicated(KEY_COLUMNS).any():
        raise ValueError("ONPE: claves duplicadas (ubigeo_inei, anio_eleccion)")
    keys = pd.MultiIndex.from_frame(capture[KEY_COLUMNS])
    onpe_index = pd.MultiIndex.from_frame(onpe[KEY_COLUMNS])
    if not keys.isin(onpe_index).all():
        raise ValueError("Captura: hay claves sin correspondencia unica en ONPE")
    # Gate 0, not annual rows: term_year == 1 and eleccion in {2014, 2018}.
    gate = _gate0_attributes(panel, expected_rows=None)
    gate_lookup = gate.set_index(KEY_COLUMNS)
    gate_values = gate_lookup.reindex(keys)[["A_EXFP", "A_EDUF"]].reset_index(drop=True)
    # Capture already carries the same frozen Gate-0 values. Verify rather than
    # choose between two sources; the panel is the source of truth for ingestion.
    for source, target in (("A_EXFP", "A_EXFP"), ("A_EDUF", "A_EDUF")):
        from_capture = pd.to_numeric(capture[source], errors="coerce").reset_index(drop=True)
        from_panel = pd.to_numeric(gate_values[target], errors="coerce")
        if not np.allclose(from_capture, from_panel, rtol=0, atol=1e-12, equal_nan=True):
            raise ValueError(f"Captura: {source} difiere de Gate 0 (term_year == 1)")

    runnerup = _manual_values(capture, RUNNERUP_FIELDS)
    runnerup_complete = runnerup.notna().all(axis=1)
    winner = _manual_values(capture, WINNER_FIELDS)
    winner_complete = winner.notna().all(axis=1)
    updates = pd.DataFrame(index=capture.index, columns=UPDATE_COLUMNS, dtype=float)
    updates["exp_runnerup"] = runnerup[RUNNERUP_FIELDS[0]]
    updates["edu_runnerup"] = runnerup[RUNNERUP_FIELDS[1]]

    mode = decision_mode(report)
    if not allow_partial:
        required_complete = runnerup_complete if mode == "EPGP_GANADOR_JNE_SEGUNDO" else (
            runnerup_complete & winner_complete
        )
        if not required_complete.all():
            fields = RUNNERUP_FIELDS if mode == "EPGP_GANADOR_JNE_SEGUNDO" else (
                RUNNERUP_FIELDS + WINNER_FIELDS
            )
            raise ValueError(
                f"Faltan CVs manuales obligatorios ({fields}); "
                f"filas incompletas={int((~required_complete).sum())}/722. "
                "Use --allow-partial para dejar esas filas NaN, sin imputarlas."
            )
    if mode == "EPGP_GANADOR_JNE_SEGUNDO":
        updates["exp_winner"] = pd.to_numeric(gate_values["A_EXFP"], errors="coerce")
        updates["edu_winner"] = pd.to_numeric(gate_values["A_EDUF"], errors="coerce")
        complete = runnerup_complete & updates[["exp_winner", "edu_winner"]].notna().all(axis=1)
    else:
        missing = ~winner_complete
        if missing.any() and not allow_partial:
            rows = (capture.loc[missing, KEY_COLUMNS].astype(str).head(5).to_dict("records"))
            raise ValueError(
                "Regla <90%: faltan jne_exp_winner_manual/jne_edu_winner_manual; "
                f"prohibido mezclar EPGP+JNE. Filas incompletas={int(missing.sum())}; {rows}"
            )
        updates["exp_winner"] = winner[WINNER_FIELDS[0]]
        updates["edu_winner"] = winner[WINNER_FIELDS[1]]
        complete = winner_complete & runnerup_complete
    # One missing manual value must not silently become a one-sided CV estimate.
    updates.loc[~complete, UPDATE_COLUMNS[:-1]] = np.nan
    margin = _validate_margin(capture, onpe)
    updates["running_var"] = compute_running_var(
        margin, updates["exp_winner"], updates["exp_runnerup"]
    )
    if np.isinf(updates.to_numpy(dtype=float)).any():
        raise ValueError("Ingesta: running_var/CVs contienen infinitos; solo NaN o finitos")
    stats = {
        "mode": mode,
        "complete": int(complete.sum()),
        "runnerup_complete": int(runnerup_complete.sum()),
        "winner_complete": int(winner_complete.sum()),
        "nan_running_var": int(updates["running_var"].isna().sum()),
        "by_year": capture.assign(_complete=complete).groupby("anio_eleccion")["_complete"].agg(
            ["size", "sum"]
        ).astype(int).to_dict("index"),
    }
    return updates, stats


def write_updates(
    *,
    capture: pd.DataFrame,
    updates: pd.DataFrame,
    onpe_path: Path,
) -> pd.DataFrame:
    """Update only five ONPE columns, preserving all other cells and row order."""
    original = pd.read_parquet(onpe_path)
    if original.duplicated(KEY_COLUMNS).any():
        raise ValueError("ONPE: claves duplicadas; no se escribe")
    out = original.copy()
    missing_columns = sorted(set(UPDATE_COLUMNS).difference(out.columns))
    if missing_columns:
        raise ValueError(f"ONPE: faltan columnas de salida: {missing_columns}")
    index = pd.MultiIndex.from_frame(out[KEY_COLUMNS])
    positions = index.get_indexer(pd.MultiIndex.from_frame(capture[KEY_COLUMNS]))
    if (positions < 0).any():
        raise ValueError("ONPE: faltan claves de captura; no se escribe")
    for column in UPDATE_COLUMNS:
        out.iloc[positions, out.columns.get_loc(column)] = updates[column].to_numpy()
    pd.testing.assert_frame_equal(
        original.drop(columns=UPDATE_COLUMNS), out.drop(columns=UPDATE_COLUMNS)
    )
    assert len(out) == len(original) and out.columns.equals(original.columns)
    backup = Path(str(onpe_path) + ".bak")
    shutil.copy2(onpe_path, backup)
    # Prove the requested backup is byte-for-byte the original before replacement.
    if backup.read_bytes() != onpe_path.read_bytes():
        raise OSError(f"Respaldo no verificable: {backup}")
    out.to_parquet(onpe_path, index=False)
    csv_path = onpe_path.with_suffix(".csv")
    if csv_path.exists():
        out.to_csv(csv_path, index=False)
    return out


def format_dry_run(report: object, capture: pd.DataFrame, calibration_path: Path) -> str:
    runnerup = _manual_values(capture, RUNNERUP_FIELDS).notna().all(axis=1)
    winner = _manual_values(capture, WINNER_FIELDS).notna().all(axis=1)
    both = runnerup & winner
    rule = (
        "PENDIENTE (evaluados < 30)"
        if report.evaluated < 30
        else "EPGP ganador + JNE segundo (>=27/30)"
        if report.concordant >= 27
        else "JNE ganador y segundo (<=26/30); sin mezcla"
    )
    return "\n".join([
        format_report(report, calibration_path),
        f"Progreso calibracion: {report.evaluated}/30 evaluados; "
        f"{report.concordant} concordantes; decision={rule}",
        f"Progreso Lote 1: {int(both.sum())}/722 filas con ambos candidatos completos; "
        f"segundo completo={int(runnerup.sum())}/722; ganador completo={int(winner.sum())}/722",
        f"Regla activa: {rule}",
        "DRY-RUN: no se escribio ningun parquet ni CSV.",
    ])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calibration", type=Path, default=DEFAULT_CALIBRATION)
    parser.add_argument("--capture", type=Path, default=DEFAULT_CAPTURE)
    parser.add_argument("--onpe", type=Path, default=DEFAULT_ONPE, help=argparse.SUPPRESS)
    parser.add_argument("--panel", type=Path, default=DEFAULT_PANEL, help=argparse.SUPPRESS)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--allow-partial", action="store_true")
    args = parser.parse_args(argv)
    try:
        calibration, capture, report = load_collections(args.calibration, args.capture)
        automatic_dry_run = sheets_empty(calibration, capture)
        if args.dry_run or automatic_dry_run:
            if automatic_dry_run and not args.dry_run:
                print("Hojas vacias: se activa --dry-run automaticamente.")
            print(format_dry_run(report, capture, args.calibration))
            return 0
        onpe = pd.read_parquet(args.onpe)
        panel = pd.read_parquet(args.panel)
        updates, stats = prepare_updates(
            calibration=calibration, capture=capture, report=report, onpe=onpe, panel=panel,
            allow_partial=args.allow_partial,
        )
        write_updates(capture=capture, updates=updates, onpe_path=args.onpe)
        print(f"Regla activa: {stats['mode']}; filas completas={stats['complete']}/722")
        print(f"Por anio (total/completas): {stats['by_year']}")
        print(f"running_var NaN por empate o dato faltante: {stats['nan_running_var']}")
        print(f"Respaldo: {args.onpe}.bak; actualizados solo: {UPDATE_COLUMNS}")
        return 0
    except (FileNotFoundError, ValueError, KeyError, OSError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
