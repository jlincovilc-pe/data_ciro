"""Calibration decisions, text identifiers, and the side-effect-free phase-0 fixture."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

import check_calibration
import export_rdd_collection as collection
from common import REPORTS


def write_calibration(tmp_path, concordant_count: int):
    rows = []
    for index in range(30):
        ubigeo = "050909" if index == 0 else "090719" if index == 1 else f"{100000 + index:06d}"
        status = (
            "CONCORDANTE" if index < concordant_count else "DISCORDANTE_EXPERIENCIA"
        )
        rows.append({
            "anio_eleccion": "2014" if index < 15 else "2018",
            "ubigeo_inei": ubigeo,
            "ubigeo_onpe": f"{200000 + index:06d}",
            "jne_exp_winner_manual": "3",
            "jne_edu_winner_manual": "12",
            "jne_djhv_url": "https://example.test/djhv",
            "concordancia_epgp_jne": status,
        })
    path = tmp_path / f"calibration_{concordant_count}_of_30.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def test_27_of_30_passes_and_collects_only_second_place(tmp_path):
    report = check_calibration.check_csv(write_calibration(tmp_path, 27))
    assert report.valid
    assert (report.concordant, report.evaluated) == (27, 30)
    assert report.concordance_pct == pytest.approx(90.0)
    assert "27/30 (90.0%)" in report.decision
    assert "solo 2do lugar (722 registros)" in report.decision
    assert "1,444 registros" not in report.decision


def test_26_of_30_fails_and_collects_first_and_second_place(tmp_path):
    report = check_calibration.check_csv(write_calibration(tmp_path, 26))
    assert report.valid
    assert (report.concordant, report.evaluated) == (26, 30)
    assert report.concordance_pct == pytest.approx(100 * 26 / 30)
    assert "26/30 (86.7%)" in report.decision
    assert "1ro y 2do lugar (1,444 registros)" in report.decision
    assert "no mezclar fuentes" in report.decision


def test_csv_identifiers_keep_leading_zeros_and_empty_rows_are_pending(tmp_path):
    path = write_calibration(tmp_path, 0)
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    frame.loc[:, collection.AUDIT_COLUMNS] = ""
    frame.to_csv(path, index=False)

    loaded = check_calibration.read_calibration(path)
    assert loaded["ubigeo_inei"].tolist()[:2] == ["050909", "090719"]
    assert loaded.map(type).eq(str).all().all()
    report = check_calibration.check_frame(loaded)
    assert report.valid
    assert (report.completed, report.pending) == (0, 30)
    assert (report.concordant, report.evaluated) == (0, 0)
    assert report.concordance_pct is None
    assert "PENDIENTE" in report.decision and "0 evaluados" in report.decision
    assert "27/30" in report.decision


def calibration_with_statuses(concordant=0, discordant=0, no_evaluable=0, empty=0):
    assert concordant + discordant + no_evaluable + empty == 30
    statuses = (
        ["CONCORDANTE"] * concordant
        + ["DISCORDANTE_EXPERIENCIA"] * discordant
        + ["NO_EVALUABLE"] * no_evaluable
        + [""] * empty
    )
    return pd.DataFrame({
        "anio_eleccion": ["2014"] * 15 + ["2018"] * 15,
        "ubigeo_inei": [f"{index:06d}" for index in range(30)],
        "ubigeo_onpe": [f"{index + 100:06d}" for index in range(30)],
        "jne_exp_winner_manual": ["3"] * 30,
        "jne_edu_winner_manual": ["12"] * 30,
        "jne_djhv_url": ["https://example.test/djhv"] * 30,
        "concordancia_epgp_jne": statuses,
    })


@pytest.mark.parametrize(
    ("counts", "expected"),
    [
        ((27, 0, 3, 0), "USAR_EPGP_GANADOR_Y_RECOLECTAR_SOLO_2DO"),
        ((25, 4, 1, 0), "NO_MEZCLAR_FUENTES_RECOLECTAR_1RO_Y_2DO"),
        ((26, 2, 2, 0), "PENDIENTE"),
    ],
)
def test_fixed_denominator_boundaries_with_no_evaluable(counts, expected):
    report = check_calibration.check_frame(calibration_with_statuses(*counts))
    assert report.valid
    assert expected in report.decision
    assert (report.concordant, report.discordant, report.no_evaluable, report.empty) == counts
    assert report.evaluated == 30
    assert report.concordance_pct == pytest.approx(100 * counts[0] / 30)


def test_partial_coverage_and_fully_empty_sample_stay_pending():
    partial = check_calibration.check_frame(
        calibration_with_statuses(concordant=27, no_evaluable=2, empty=1)
    )
    assert "USAR_EPGP_GANADOR_Y_RECOLECTAR_SOLO_2DO" in partial.decision
    assert "AVISO: cobertura parcial (29/30 evaluados)" in check_calibration.format_report(partial)

    empty = check_calibration.check_frame(calibration_with_statuses(empty=30))
    assert empty.concordance_pct is None
    assert "PENDIENTE" in empty.decision and "0 evaluados" in empty.decision


def test_invalid_concordance_value_cannot_pass_threshold():
    frame = calibration_with_statuses(concordant=27, no_evaluable=3)
    frame.loc[29, "concordancia_epgp_jne"] = "DISCORDANTE_AMBOS"
    report = check_calibration.check_frame(frame)
    assert not report.valid
    assert "fuera de dominio" in report.decision
    assert "solo 2do lugar" not in report.decision


def test_phase0_main_does_not_modify_committed_audit():
    path = REPORTS / "audit_fase0.json"
    committed = json.loads(path.read_text(encoding="utf-8"))
    assert committed["ubigeo"]["catalog_found"] is True
    assert committed["missing"] == {"A_EXFP": 111, "EDAD": 108}
    before = hashlib.sha256(path.read_bytes()).hexdigest()

    script = Path(__file__).resolve().parents[1] / "src" / "01_audit_ubigeo.py"
    spec = importlib.util.spec_from_file_location("phase0_hash_test", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    audit = module.main(write_report=False)

    after = hashlib.sha256(path.read_bytes()).hexdigest()
    assert audit["n_rows"] == 13136
    assert audit["missing"]["A_EXFP"] == 111
    assert audit["missing"]["EDAD"] == 108
    assert after == before


def test_workbook_templates_sort_by_absolute_margin_and_format_codes(tmp_path):
    count = 722
    lote1 = pd.DataFrame({
        "anio_eleccion": [2014] * count,
        "ubigeo_inei": [f"{index:06d}" for index in range(count)],
        "ubigeo_onpe": [f"{index + 1000:06d}" for index in range(count)],
        "margen": [(index - count / 2) / 10000 for index in range(count)],
        "mayor_id": [f"{index:08d}" for index in range(count)],
    })
    calibration = pd.DataFrame({
        "ubigeo_inei": ["050909"],
        "ubigeo_onpe": ["090719"],
        "mayor_id": ["01234567"],
    })
    paths = collection.export_workbook_templates(lote1, calibration, tmp_path)
    assert [path.name for path in paths] == [
        "calibration_sample_30_winners.xlsx", "targets_lote1_bw05_sorted.xlsx"
    ]

    target_book = openpyxl.load_workbook(paths[1])
    target_sheet = target_book.active
    headers = [cell.value for cell in target_sheet[1]]
    assert headers == ["priority_rank", *lote1.columns]
    assert [target_sheet.cell(row=row, column=1).value for row in (2, 723)] == [1, 722]
    margin_column = headers.index("margen") + 1
    margins = [abs(target_sheet.cell(row=row, column=margin_column).value) for row in range(2, 724)]
    assert margins == sorted(margins)
    for column in collection.TEXT_COLUMNS:
        index = headers.index(column) + 1
        assert isinstance(target_sheet.cell(row=2, column=index).value, str)
        assert target_sheet.cell(row=2, column=index).number_format == "@"

    calibration_sheet = openpyxl.load_workbook(paths[0]).active
    assert calibration_sheet["A2"].value == "050909"
    assert calibration_sheet["B2"].value == "090719"
    for column in ("A", "B", "C"):
        assert calibration_sheet[f"{column}2"].number_format == "@"
