"""Validate the frozen 30-winner JNE calibration and its collection decision.

Usage: ``python src/check_calibration.py [--csv PATH] [--export-templates]``.
All CSV fields are read as strings; identifiers are never converted to numbers.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from export_rdd_collection import (
    AUDIT_COLUMNS,
    INTERIM,
    build_and_export_templates,
)

DEFAULT_CSV = INTERIM / "rdd_collection" / "calibration_sample_30_winners.csv"
CONCORDANCE_COLUMN = "concordancia_epgp_jne"
CODE_COLUMNS = ("ubigeo_inei", "ubigeo_onpe")
KEY_COLUMNS = ["anio_eleccion", "ubigeo_inei"]


@dataclass
class CalibrationReport:
    """Validation details and the pre-specified EPGP/JNE collection decision."""

    rows: int
    coverage: dict[str, int]
    completed: int
    pending: int
    empty_manual: dict[str, int]
    concordant: int
    evaluated: int
    no_evaluable: int
    concordance_pct: float | None
    decision: str
    errors: list[str] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not self.errors


def read_calibration(path: str | Path) -> pd.DataFrame:
    """Read every field as text, including codes with leading zeros."""
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def _text(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def decision_for(concordant: int, evaluated: int) -> tuple[float | None, str]:
    """Frozen boundary: >=27/30 uses second place only; <=26/30 uses both."""
    if not 0 <= concordant <= evaluated:
        raise ValueError("El numero concordante debe estar entre cero y el total evaluado")
    if evaluated == 0:
        return None, (
            "DECISION: PENDIENTE (0 evaluados) (evaluados 0/30 < 30); "
            "umbral >= 90% = >= 27/30. No se decide la recoleccion hasta diligenciar la muestra."
        )
    percentage = 100.0 * concordant / evaluated
    if evaluated < 30:
        return percentage, (
            f"DECISION: PENDIENTE (evaluados {evaluated}/30 < 30); "
            f"{concordant}/{evaluated} ({percentage:.1f}%) es un porcentaje parcial. "
            "La regla >= 27/30 o <= 26/30 solo es valida con los 30 evaluados."
        )
    if percentage >= 90.0:
        detail = "concordancia >= 90%; recolectar solo 2do lugar (722 registros)"
    else:
        detail = (
            "concordancia < 90%; recolectar 1ro y 2do lugar (1,444 registros); "
            "no mezclar fuentes"
        )
    return percentage, f"DECISION: {concordant}/{evaluated} ({percentage:.1f}%); {detail}"


def check_frame(
    frame: pd.DataFrame,
    *,
    expected_coverage: dict[str, int] | None = None,
) -> CalibrationReport:
    """Check identifiers, keys, manual completion, and EPGP/JNE concordance."""
    expected_coverage = expected_coverage or {"2014": 15, "2018": 15}
    errors: list[str] = []
    required = ["anio_eleccion", *CODE_COLUMNS, *AUDIT_COLUMNS]
    missing_columns = [column for column in required if column not in frame.columns]
    if missing_columns:
        raise ValueError(f"Faltan columnas obligatorias: {missing_columns}")

    for column in required:
        frame[column] = frame[column].map(_text)
    for column in CODE_COLUMNS:
        invalid = ~frame[column].str.fullmatch(r"\d{6}")
        for row_number, value in frame.loc[invalid, column].items():
            errors.append(
                f"{column} debe tener exactamente 6 digitos: fila {row_number + 2}={value!r}"
            )

    duplicated = frame.duplicated(KEY_COLUMNS, keep=False)
    if duplicated.any():
        keys = frame.loc[duplicated, KEY_COLUMNS].drop_duplicates().to_dict("records")
        errors.append(f"Claves duplicadas (anio_eleccion, ubigeo_inei): {keys}")

    coverage = frame["anio_eleccion"].value_counts().sort_index().to_dict()
    for year, expected in expected_coverage.items():
        actual = int(coverage.get(year, 0))
        if actual != expected:
            errors.append(f"Cobertura {year}: {actual} filas; se esperaban {expected}")
    unexpected = sorted(set(coverage) - set(expected_coverage))
    if unexpected:
        errors.append(f"Elecciones fuera de la cobertura esperada: {unexpected}")

    empty_manual = {
        column: int(frame[column].eq("").sum()) for column in AUDIT_COLUMNS
    }
    completed_mask = frame[AUDIT_COLUMNS].ne("").all(axis=1)
    completed = int(completed_mask.sum())
    pending = int(len(frame) - completed)
    evaluated_mask = frame[CONCORDANCE_COLUMN].ne("")
    evaluated = int(evaluated_mask.sum())
    concordant = int(
        frame.loc[evaluated_mask, CONCORDANCE_COLUMN].str.upper().eq("CONCORDANTE").sum()
    )
    no_evaluable = int(
        frame[CONCORDANCE_COLUMN].str.upper().eq("NO_EVALUABLE").sum()
    )
    percentage, decision = decision_for(concordant, evaluated)
    return CalibrationReport(
        rows=len(frame),
        coverage={str(year): int(count) for year, count in coverage.items()},
        completed=completed,
        pending=pending,
        empty_manual=empty_manual,
        concordant=concordant,
        evaluated=evaluated,
        no_evaluable=no_evaluable,
        concordance_pct=percentage,
        decision=decision,
        errors=errors,
    )


def check_csv(
    path: str | Path = DEFAULT_CSV,
    *,
    expected_coverage: dict[str, int] | None = None,
) -> CalibrationReport:
    return check_frame(read_calibration(path), expected_coverage=expected_coverage)


def format_report(report: CalibrationReport, path: str | Path = DEFAULT_CSV) -> str:
    lines = [
        f"CSV: {path}",
        f"Filas: {report.rows}; cobertura: {report.coverage}; "
        "esperada: {'2014': 15, '2018': 15}",
    ]
    lines.extend(
        f"ERROR: {error}" for error in report.errors
    )
    lines.append(f"Filas completadas: {report.completed}; pendientes: {report.pending}")
    lines.extend(
        f"Vacios en {column}: {count}" for column, count in report.empty_manual.items()
    )
    if report.evaluated:
        lines.append(
            f"Concordancia EPGP-vs-JNE: {report.concordant}/{report.evaluated} "
            f"({report.concordance_pct:.1f}%)"
        )
    else:
        lines.append("Concordancia EPGP-vs-JNE: 0/0 (pendiente; sin division por cero)")
    lines.append(
        f"NO_EVALUABLE: {report.no_evaluable}; se conserva en el denominador de evaluados "
        "y cuenta como no concordante (regla conservadora; no infla la concordancia)."
    )
    if report.evaluated < 30:
        lines.append(
            f"AVISO: denominador parcial ({report.evaluated}/30 < 30); "
            "la decision de recoleccion permanece PENDIENTE aunque el porcentaje sea >= 90%."
        )
    lines.extend([
        "Umbral congelado: >= 90% (>= 27/30) -> solo 2do lugar (722 registros); "
        "< 90% (<= 26/30) -> 1ro y 2do lugar (1,444 registros), sin mezclar fuentes. "
        "La decision solo es valida con 30/30 evaluados.",
        report.decision,
    ])
    return "\n".join(lines)


def validate_targets(path: str | Path) -> list[str]:
    """Apply the same six-digit text-code contract to lote 1, if present."""
    errors: list[str] = []
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    for column in CODE_COLUMNS:
        if column not in frame.columns:
            errors.append(f"Falta columna obligatoria en lote 1: {column}")
            continue
        invalid = ~frame[column].str.strip().str.fullmatch(r"\d{6}")
        for row_number, value in frame.loc[invalid, column].items():
            errors.append(
                f"Lote 1 {column}: fila {row_number + 2}={value!r}; "
                "se esperaban exactamente 6 digitos"
            )
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument(
        "--export-templates",
        action="store_true",
        help="Reconstruye los dos XLSX desde export_rdd_collection.py sin reescribir CSV",
    )
    args = parser.parse_args(argv)
    report = check_csv(args.csv)
    print(format_report(report, args.csv))

    targets_path = args.csv.parent / "targets_lote1_bw05.csv"
    if targets_path.is_file():
        target_errors = validate_targets(targets_path)
        if target_errors:
            print(f"CSV lote 1: {targets_path}")
            for error in target_errors:
                print(f"ERROR: {error}")
            report.errors.extend(target_errors)
        else:
            print(f"Lote 1: ubigeo_inei y ubigeo_onpe tienen 6 digitos ({targets_path})")

    if args.export_templates:
        for path in build_and_export_templates():
            print(f"Plantilla XLSX: {path}")
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
