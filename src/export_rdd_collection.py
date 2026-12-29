"""Exporta lotes de recoleccion RDD sin modificar los insumos del panel.

Uso: ``python3 src/export_rdd_collection.py`` reconstruye los CSV originales.
``python3 src/export_rdd_collection.py --capture`` crea una sola vez la captura
manual del lote 1 sin reescribir targets/calibracion ni los XLSX. La semilla de
calibracion es 20261223; los terciles se calculan por eleccion en Gate 0 <= 0.05.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from common import INTERIM, PROCESSED  # noqa: E402

SEED = 20261223
CLOSE_BANDWIDTH = 0.05
OUTER_BANDWIDTH = 0.10
OUTPUT_COLUMNS = [
    "anio_eleccion", "ubigeo_inei", "ubigeo_onpe", "margen",
    "partido_1ro", "partido_2do", "mayor_id", "mayor_partido",
    "onpe_jne_status", "onpe_jne_match", "A_EXFP", "A_EDUF",
]
CALIBRATION_COLUMNS = [
    "anio_eleccion", "ubigeo_inei", "ubigeo_onpe", "distrito", "provincia",
    "departamento", "margin_of_victory", "partido_1ro", "mayor_id",
    "mayor_nombres", "mayor_apellido_paterno", "mayor_apellido_materno",
    "A_EXFP", "A_EDUF", "EDAD", "jne_exp_winner_manual",
    "jne_edu_winner_manual", "jne_djhv_url", "concordancia_epgp_jne",
]
AUDIT_COLUMNS = [
    "jne_exp_winner_manual", "jne_edu_winner_manual", "jne_djhv_url",
    "concordancia_epgp_jne",
]
CAPTURE_MANUAL_COLUMNS = [
    "jne_exp_runnerup_manual", "jne_edu_runnerup_manual", "jne_djhv_url_runnerup",
    "jne_exp_winner_manual", "jne_edu_winner_manual", "jne_djhv_url_winner",
    "notas_codificacion",
]


def _normalise_code(series: pd.Series) -> pd.Series:
    return (
        series.astype("string").str.strip().str.replace(r"\.0$", "", regex=True).str.zfill(6)
    )


def _load_inputs() -> tuple[pd.DataFrame, pd.DataFrame]:
    onpe = pd.read_parquet(INTERIM / "onpe_district_margins.parquet")
    panel = pd.read_parquet(PROCESSED / "master_panel.parquet")
    if onpe.shape not in {(4940, 27), (4940, 29)}:
        raise ValueError(
            f"ONPE cambio de esquema/tamano: {onpe.shape}; se esperaba (4940, 27 o 29)"
        )
    if len(panel) != 13136:
        raise ValueError(f"master_panel debe conservar 13136 filas; tiene {len(panel)}")
    if onpe.duplicated(["ubigeo_inei", "anio_eleccion"]).any():
        raise ValueError("ONPE tiene claves distrito-eleccion duplicadas")
    if panel.duplicated(["ubigeo_inei", "anio"]).any():
        raise ValueError("master_panel tiene claves distrito-anio duplicadas")
    onpe = onpe.copy()
    onpe["ubigeo_inei"] = _normalise_code(onpe["ubigeo_inei"])
    onpe["ubigeo_onpe"] = _normalise_code(onpe["ubigeo_onpe"])
    onpe["margin_of_victory"] = pd.to_numeric(onpe["margin_of_victory"], errors="raise")
    return onpe, panel


def _gate0_attributes(panel: pd.DataFrame, *, prefer_t1: bool = False) -> pd.DataFrame:
    """Una fila por distrito-eleccion, siempre con rasgos de term_year == 1."""
    columns = ["ubigeo_inei", "eleccion", "term_year", "margin_of_victory",
               "A_EXFP", "A_EDUF", "EDAD"]
    t1_aliases = {"A_EXFP": "mayor_exp_years_t1", "A_EDUF": "mayor_edu_years_t1"}
    available_aliases = {raw: alias for raw, alias in t1_aliases.items() if alias in panel}
    columns.extend(available_aliases.values())
    term_year = pd.to_numeric(panel["term_year"], errors="coerce")
    expected_years = (
        pd.to_numeric(panel["anio"], errors="coerce")
        - pd.to_numeric(panel["eleccion"], errors="coerce")
    )
    first_year = term_year.eq(1) & expected_years.eq(1)
    base = panel.loc[first_year, columns].copy()
    if base.duplicated(["ubigeo_inei", "eleccion"]).any():
        raise ValueError("term_year == 1 no identifica un unico registro por distrito-eleccion")
    for raw, alias in available_aliases.items():
        left = pd.to_numeric(base[raw], errors="coerce")
        right = pd.to_numeric(base[alias], errors="coerce")
        if not (left.eq(right) | (left.isna() & right.isna())).all():
            raise ValueError(f"{raw} de term_year == 1 no coincide con {alias}")
        if prefer_t1:
            base[raw] = base[alias]
    base = base.drop(columns=list(available_aliases.values()))
    base = base.loc[pd.to_numeric(base["eleccion"], errors="coerce").isin([2014, 2018])]
    base["ubigeo_inei"] = _normalise_code(base["ubigeo_inei"])
    base["eleccion"] = pd.to_numeric(base["eleccion"], errors="raise").astype(int)
    base["margin_of_victory"] = pd.to_numeric(base["margin_of_victory"], errors="raise")
    if len(base) != 3284 or base.duplicated(["ubigeo_inei", "eleccion"]).any():
        raise ValueError("El universo Gate 0 debe tener 1642 distritos x 2 elecciones")
    return base.rename(columns={"eleccion": "anio_eleccion"}).sort_values(
        ["anio_eleccion", "ubigeo_inei"]
    ).reset_index(drop=True)


def _close_gate0(onpe: pd.DataFrame, gate: pd.DataFrame) -> pd.DataFrame:
    close = gate.loc[gate["margin_of_victory"].abs().le(CLOSE_BANDWIDTH + 1e-12)].copy()
    merged = close.merge(
        onpe,
        on=["ubigeo_inei", "anio_eleccion"],
        how="left",
        validate="one_to_one",
        suffixes=("_gate0", ""),
        indicator=True,
    )
    if not merged["_merge"].eq("both").all():
        raise ValueError("Hay distritos del anillo Gate 0 sin correspondencia ONPE")
    np.testing.assert_allclose(
        merged["margin_of_victory_gate0"], merged["margin_of_victory"],
        rtol=0, atol=1e-12,
    )
    return merged.drop(columns=["_merge", "margin_of_victory_gate0", "term_year"])


def _target_frame(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    out["margen"] = out["margin_of_victory"]
    return out[OUTPUT_COLUMNS].sort_values(
        ["anio_eleccion", "ubigeo_inei"]
    ).reset_index(drop=True)


def build_targets(onpe: pd.DataFrame, panel: pd.DataFrame) -> tuple[
    pd.DataFrame, pd.DataFrame, pd.DataFrame
]:
    gate = _gate0_attributes(panel)
    close = _close_gate0(onpe, gate)
    lote1 = _target_frame(close)
    expected = lote1["anio_eleccion"].value_counts().to_dict()
    if len(lote1) != 722 or expected != {2014: 361, 2018: 361}:
        raise ValueError(f"Lote 1 inesperado: {len(lote1)} filas, {expected}")

    in_band = onpe["anio_eleccion"].isin([2014, 2018]) & onpe[
        "margin_of_victory"
    ].abs().gt(CLOSE_BANDWIDTH + 1e-12) & onpe[
        "margin_of_victory"
    ].abs().le(OUTER_BANDWIDTH + 1e-12)
    gate_membership = gate[[
        "ubigeo_inei", "anio_eleccion", "A_EXFP", "A_EDUF"
    ]].assign(_in_gate0=True)
    outer = onpe.loc[in_band].merge(
        gate_membership,
        on=["ubigeo_inei", "anio_eleccion"],
        how="left",
        validate="one_to_one",
    )
    # Pertenencia al universo Gate 0 completo (1642 distritos), no solo al anillo <=.05.
    outer["in_gate0"] = outer["_in_gate0"].eq(True)
    outer = outer.sort_values(["anio_eleccion", "ubigeo_inei"]).reset_index(drop=True)
    lote2 = _target_frame(outer.drop(columns="_in_gate0"))
    lote2.insert(3, "in_gate0", outer["in_gate0"])
    keys = ["anio_eleccion", "ubigeo_inei"]
    if lote1.merge(lote2, on=keys, how="inner").shape[0]:
        raise ValueError("Los lotes 1 y 2 se solapan")
    return lote1, lote2, close


def build_calibration_sample(close_gate0: pd.DataFrame, seed: int = SEED) -> pd.DataFrame:
    """Cinco ganadores por tercil de margen y eleccion, con semilla fija por estrato."""
    universe = close_gate0.sort_values(["anio_eleccion", "ubigeo_inei"]).copy()
    universe["_tercile"] = universe.groupby("anio_eleccion")["margin_of_victory"].transform(
        lambda values: pd.qcut(values, 3, labels=["T1", "T2", "T3"])
    )
    pieces = []
    for (_, _), stratum in universe.groupby(["anio_eleccion", "_tercile"], observed=True):
        pieces.append(stratum.sample(n=5, random_state=seed))
    sample = pd.concat(pieces).sort_values(
        ["anio_eleccion", "_tercile", "ubigeo_inei"]
    ).copy()
    if len(sample) != 30 or sample["anio_eleccion"].value_counts().to_dict() != {2014: 15, 2018: 15}:
        raise ValueError("La muestra de calibracion debe tener 15 ganadores por eleccion")
    for column in AUDIT_COLUMNS:
        sample[column] = ""
    return sample[CALIBRATION_COLUMNS].reset_index(drop=True)


def _write_protocol(directory: Path, lote1: pd.DataFrame, lote2: pd.DataFrame) -> None:
    membership = lote2.groupby(["anio_eleccion", "in_gate0"]).size().to_dict()
    lines = [
        "# Protocolo de lotes RDD y auditoria manual de ganadores",
        "",
        "Generado con `python3 src/export_rdd_collection.py`; los parquet de entrada no se modifican.",
        "",
        "## Poblaciones y cortes",
        "",
        f"- `targets_lote1_bw05.csv`: {len(lote1)} filas, 361 de 2014 y 361 de 2018. "
        "Interseccion del universo Gate 0 (1642 distritos del panel) con `|margin_of_victory| <= 0.05`.",
        f"- `targets_lote2_bw05_10.csv`: {len(lote2)} filas ONPE con `0.05 < |margen| <= 0.10`. "
        "`in_gate0` indica pertenencia al universo Gate 0 completo, no al lote 1.",
        f"- Lote 2 por eleccion y pertenencia: {membership}.",
        "- `margen` reproduce `onpe_district_margins.margin_of_victory`; no se recalcula. "
        "Los identificadores y `mayor_id` se tratan como texto para conservar ceros iniciales.",
        "- Los atributos EPGP se toman del primer ano de cada mandato (`term_year == 1`) "
        "y se cruzan con ONPE por `ubigeo_inei + anio_eleccion`. Un faltante de A_EXFP/A_EDUF "
        "fuera de Gate 0 significa no pertenencia al panel, no experiencia/educacion cero.",
        "- Las particiones son mutuamente excluyentes por construccion; el exportador lo verifica.",
        "",
        "## Muestra de calibracion",
        "",
        "Poblacion: los 722 ganadores del lote 1. Por separado en 2014 y 2018 se calcularon "
        "terciles empiricos del margen con `pandas.qcut(q=3)`. Se seleccionaron 5 ganadores "
        "de cada tercil y eleccion (30 total), sin reemplazo. Cada llamada por estrato usa "
        "`DataFrame.sample(n=5, random_state=20261223)`; las filas se ordenan antes por eleccion "
        "y ubigeo. La semilla fija es **20261223** y se reutiliza deliberadamente en cada estrato.",
        "",
        "## Diligenciamiento JNE (columnas inicialmente vacias)",
        "",
        "1. Confirmar proceso electoral, distrito y alcalde distrital ganador. Verificar que el DNI "
        "de la DJHV coincide con `mayor_id`; no sustituirlo por similitud de nombres.",
        "2. Guardar en `jne_djhv_url` la URL exacta de la declaracion jurada de hoja de vida consultada.",
        "3. Transcribir en `jne_exp_winner_manual` los anos de experiencia previa en gestion publica "
        "declarados en la DJHV. En `jne_edu_winner_manual`, los anos de educacion formal segun la "
        "misma DJHV. No convertir ausencia de informacion en cero; dejar vacio si no es evaluable.",
        "4. Comparar con `A_EXFP` (experiencia publica previa) y `A_EDUF` (anos de educacion formal) "
        "de EPGP. Usar en `concordancia_epgp_jne`: `CONCORDANTE`, `DISCORDANTE_EXPERIENCIA`, "
        "`DISCORDANTE_EDUCACION` o `NO_EVALUABLE`. Igualdad numerica despues "
        "de una regla de redondeo documentada; si las definiciones difieren, usar `NO_EVALUABLE` "
        "en vez de imponer equivalencia.",
        "5. Estas celdas son para auditoria manual: este exportador siempre las deja vacias y no "
        "rellena experiencia, educacion ni concordancia automaticamente.",
        "",
    ]
    (directory / "README.md").write_text("\n".join(lines), encoding="utf-8")


TEXT_COLUMNS = ("ubigeo_inei", "ubigeo_onpe", "mayor_id")


def _write_workbook(frame: pd.DataFrame, path: Path, sheet_name: str) -> None:
    """Write identifiers as text so spreadsheet software cannot drop leading zeros."""
    output = frame.copy()
    for column in TEXT_COLUMNS:
        if column in output.columns:
            output[column] = output[column].map(
                lambda value: "" if pd.isna(value) else str(value)
            )
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        output.to_excel(writer, sheet_name=sheet_name, index=False)
        sheet = writer.book[sheet_name]
        for column in TEXT_COLUMNS:
            if column not in output.columns:
                continue
            index = output.columns.get_loc(column) + 1
            for row in range(2, sheet.max_row + 1):
                sheet.cell(row=row, column=index).number_format = "@"


def export_workbook_templates(
    lote1: pd.DataFrame,
    calibration: pd.DataFrame,
    directory: Path | None = None,
) -> list[Path]:
    """Export the two manual-entry workbooks without rewriting any collection CSV."""
    try:
        import openpyxl  # noqa: F401
    except ImportError:
        print("openpyxl no esta disponible; no se exportaron plantillas XLSX")
        return []

    directory = directory or INTERIM / "rdd_collection"
    directory.mkdir(parents=True, exist_ok=True)
    ordered = lote1.assign(_abs_margen=pd.to_numeric(lote1["margen"], errors="raise").abs())
    ordered = ordered.sort_values(
        ["_abs_margen", "anio_eleccion", "ubigeo_inei"], kind="stable"
    ).drop(columns="_abs_margen").reset_index(drop=True)
    ordered.insert(0, "priority_rank", range(1, len(ordered) + 1))

    calibration_path = directory / "calibration_sample_30_winners.xlsx"
    targets_path = directory / "targets_lote1_bw05_sorted.xlsx"
    _write_workbook(calibration, calibration_path, "calibration")
    _write_workbook(ordered, targets_path, "targets_lote1")
    return [calibration_path, targets_path]


def build_capture_lote1(targets_path: Path | None = None) -> pd.DataFrame:
    """Build the 722-row manual-capture sheet from the frozen lote-1 targets.

    All fields remain text. priority_rank is the final column, 1 is the smallest
    absolute margin, and (anio_eleccion, ubigeo_inei) breaks absolute-margin ties.
    The runner-up and winner manual fields are intentionally empty.
    """
    targets_path = targets_path or INTERIM / "rdd_collection" / "targets_lote1_bw05.csv"
    frame = pd.read_csv(targets_path, dtype=str, keep_default_na=False)
    missing = sorted(set(OUTPUT_COLUMNS).difference(frame.columns))
    if missing:
        raise ValueError(f"Faltan columnas en targets lote 1: {missing}")
    frame = frame[OUTPUT_COLUMNS].copy()
    if len(frame) != 722:
        raise ValueError(f"Capture lote 1 requiere 722 filas; tiene {len(frame)}")
    for column in ("ubigeo_inei", "ubigeo_onpe"):
        frame[column] = _normalise_code(frame[column]).fillna("")
        invalid = ~frame[column].str.fullmatch(r"\d{6}")
        if invalid.any():
            values = frame.loc[invalid, column].head(5).tolist()
            raise ValueError(f"{column} debe tener 6 digitos numericos: {values}")
    if frame.duplicated(["anio_eleccion", "ubigeo_inei"]).any():
        raise ValueError("Targets lote 1 tiene claves distrito-eleccion duplicadas")
    for column in CAPTURE_MANUAL_COLUMNS:
        frame[column] = ""
    frame["priority_rank"] = 0
    frame["_abs_margen"] = pd.to_numeric(frame["margen"], errors="raise").abs()
    frame = frame.sort_values(
        ["_abs_margen", "anio_eleccion", "ubigeo_inei"], kind="stable"
    ).drop(columns="_abs_margen").reset_index(drop=True)
    frame["priority_rank"] = range(1, len(frame) + 1)
    return frame


def export_capture_lote1(
    targets_path: Path | None = None,
    output_path: Path | None = None,
) -> Path | None:
    """Create capture_lote1_bw05.csv once; an existing file is never overwritten."""
    output_path = output_path or INTERIM / "rdd_collection" / "capture_lote1_bw05.csv"
    if output_path.exists():
        print(f"Ya existe; no se sobrescribe la captura manual: {output_path}")
        return None
    capture = build_capture_lote1(targets_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with output_path.open("x", encoding="utf-8", newline="") as handle:
            capture.to_csv(handle, index=False)
    except FileExistsError:
        print(f"Ya existe; no se sobrescribe la captura manual: {output_path}")
        return None
    print(f"Captura lote 1 creada: {len(capture)} filas; {output_path}")
    return output_path


def build_and_export_templates(directory: Path | None = None) -> list[Path]:
    """Rebuild both workbooks from the frozen inputs; collection CSVs are untouched."""
    onpe, panel = _load_inputs()
    lote1, _, close = build_targets(onpe, panel)
    calibration = build_calibration_sample(close)
    return export_workbook_templates(lote1, calibration, directory)


def main() -> int:
    onpe, panel = _load_inputs()
    lote1, lote2, close = build_targets(onpe, panel)
    calibration = build_calibration_sample(close)
    directory = INTERIM / "rdd_collection"
    directory.mkdir(parents=True, exist_ok=True)
    lote1.to_csv(directory / "targets_lote1_bw05.csv", index=False)
    lote2.to_csv(directory / "targets_lote2_bw05_10.csv", index=False)
    calibration.to_csv(directory / "calibration_sample_30_winners.csv", index=False)
    _write_protocol(directory, lote1, lote2)
    templates = export_workbook_templates(lote1, calibration, directory)
    print(f"Lote 1 Gate 0 <=0.05: {len(lote1)}; {lote1.anio_eleccion.value_counts().sort_index().to_dict()}")
    print(f"Lote 2 ONPE (0.05,0.10]: {len(lote2)}; in_gate0={lote2.in_gate0.value_counts().to_dict()}")
    print(f"Calibracion: {len(calibration)}; semilla={SEED}; auditoria vacia={calibration[AUDIT_COLUMNS].eq('').all().all()}")
    print(f"Interseccion lotes: {len(lote1.merge(lote2, on=['anio_eleccion', 'ubigeo_inei']))}")
    print(f"Plantillas XLSX: {[str(path) for path in templates]}")
    return 0


def cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--capture", action="store_true",
        help="Crea capture_lote1_bw05.csv sin tocar los CSV/XLSX existentes",
    )
    args = parser.parse_args(argv)
    if args.capture:
        export_capture_lote1()
        return 0
    return main()


if __name__ == "__main__":
    raise SystemExit(cli())
