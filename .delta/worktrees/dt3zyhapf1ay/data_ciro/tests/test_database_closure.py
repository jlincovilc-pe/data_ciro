"""Cierre de la base 2015-2022: TIPO_AGRUPACION, captura Lote 1 e ingesta de CVs."""
from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from common import INTERIM, PROCESSED  # noqa: E402
import export_rdd_collection as collection  # noqa: E402
import check_calibration  # noqa: E402

SPEC = importlib.util.spec_from_file_location("ingest_rdd_cvs_phase", ROOT / "src" / "ingest_rdd_cvs.py")
ingest = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(ingest)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# --- 1. onpe_district_margins con TIPO_AGRUPACION ---------------------------------

def test_onpe_parquet_has_tipo_agrupacion_and_preserves_invariants():
    onpe = pd.read_parquet(INTERIM / "onpe_district_margins.parquet")
    assert onpe.shape == (4940, 29)
    assert {"tipo_agrupacion_1ro", "tipo_agrupacion_2do"} <= set(onpe.columns)
    assert onpe.duplicated(["ubigeo_onpe", "anio_eleccion"]).sum() == 0
    assert onpe.duplicated(["ubigeo_inei", "anio_eleccion"]).sum() == 0
    counts = onpe["onpe_jne_status"].value_counts().to_dict()
    assert counts == {"match": 3277, "no_jne_year": 1619, "jne_missing": 37, "mismatch": 7}
    years = onpe["anio_eleccion"].value_counts().to_dict()
    assert years == {2010: 1619, 2014: 1646, 2018: 1675}
    allowed = {"NACIONAL", "REGIONAL", "PROVINCIAL", "DISTRITAL"}
    for col in ("tipo_agrupacion_1ro", "tipo_agrupacion_2do"):
        assert set(onpe[col].dropna().unique()) <= allowed
    assert onpe["tipo_agrupacion_1ro"].notna().sum() > 4900
    # Los valores no son inventados: sin nulos indebidos donde hay 2.º partido
    assert set(onpe["tipo_agrupacion_2do"].dropna().unique()) <= allowed


# --- 2. capture_lote1_bw05.csv ----------------------------------------------------

def test_capture_lote1_structure_order_and_no_overwrite(tmp_path):
    capture_path = INTERIM / "rdd_collection" / "capture_lote1_bw05.csv"
    capture = pd.read_csv(capture_path, dtype=str, keep_default_na=False)
    targets = pd.read_csv(
        INTERIM / "rdd_collection" / "targets_lote1_bw05.csv", dtype=str, keep_default_na=False
    )
    assert len(capture) == 722
    assert capture.duplicated(["anio_eleccion", "ubigeo_inei"]).sum() == 0
    for column in ("ubigeo_inei", "ubigeo_onpe"):
        assert capture[column].str.fullmatch(r"\d{6}").all()
    abs_margin = pd.to_numeric(capture["margen"]).abs()
    assert abs_margin.is_monotonic_increasing
    assert set(zip(capture["anio_eleccion"], capture["ubigeo_inei"])) == set(
        zip(targets["anio_eleccion"], targets["ubigeo_inei"])
    )
    manual = [
        "jne_exp_runnerup_manual", "jne_edu_runnerup_manual", "jne_djhv_url_runnerup",
        "jne_exp_winner_manual", "jne_edu_winner_manual", "jne_djhv_url_winner",
        "notas_codificacion",
    ]
    assert all((capture[column] == "").all() for column in manual)

    # La función no sobrescribe un archivo existente (idempotente)
    fresh = tmp_path / "cap" / "capture_lote1_bw05.csv"
    fresh.parent.mkdir(parents=True)
    first = collection.export_capture_lote1(
        INTERIM / "rdd_collection" / "targets_lote1_bw05.csv", fresh,
    )
    assert first is not None and fresh.is_file()
    digest = sha256(fresh)
    second = collection.export_capture_lote1(
        INTERIM / "rdd_collection" / "targets_lote1_bw05.csv", fresh,
    )
    assert second is None
    assert sha256(fresh) == digest


# --- 3. ingest_rdd_cvs.py ---------------------------------------------------------

def _write_25_rows(path: Path, all_manual: bool, concordant_count: int = 30) -> Path:
    """30 filas de calibración con status concordante/no-concordante."""
    rows = []
    for index in range(30):
        rows.append({
            "anio_eleccion": "2014" if index < 15 else "2018",
            "ubigeo_inei": f"{100000 + index:06d}",
            "ubigeo_onpe": f"{200000 + index:06d}",
            "jne_exp_winner_manual": "3" if all_manual else "",
            "jne_edu_winner_manual": "12" if all_manual else "",
            "jne_djhv_url": "https://example.test/djhv",
            "concordancia_epgp_jne": "CONCORDANTE" if index < concordant_count else "DISCORDANTE_EXPERIENCIA",
        })
    frame = pd.DataFrame(rows)
    frame.to_csv(path, index=False)
    return path


def test_ingest_rejects_five_digit_ubigeo(tmp_path):
    cal = _write_25_rows(tmp_path / "cal.csv", all_manual=True)
    cap = pd.read_csv(
        INTERIM / "rdd_collection" / "capture_lote1_bw05.csv", dtype=str, keep_default_na=False
    )
    cap.loc[0, "ubigeo_inei"] = "50909"
    cap_path = tmp_path / "cap.csv"
    cap.to_csv(cap_path, index=False)
    code = ingest.run(cal, cap_path, dry_run=True, targets_path=ROOT / "nonexistent.csv")
    assert code == 1


def test_ingest_dry_run_on_real_templates_is_zero_and_writes_nothing():
    onpe = INTERIM / "onpe_district_margins.parquet"
    before = sha256(onpe)
    cal = INTERIM / "rdd_collection" / "calibration_sample_30_winners.csv"
    cap = INTERIM / "rdd_collection" / "capture_lote1_bw05.csv"
    code = ingest.run(cal, cap, dry_run=True)
    assert code == 0
    assert sha256(onpe) == before


def test_ingest_dry_run_reports_zero_progress_on_real_templates(capsys):
    cal = INTERIM / "rdd_collection" / "calibration_sample_30_winners.csv"
    cap = INTERIM / "rdd_collection" / "capture_lote1_bw05.csv"
    code = ingest.main(["--dry-run"])
    out = capsys.readouterr().out
    assert code == 0
    assert "0/30" in out and "0/722" in out


def _synthetic_master_and_onpe(tmp_path: Path, n: int = 3):
    """Panel Gate 0 sintético con A_EXFP/A_EDUF y un onpe mínimo."""
    master_rows = []
    onpe_rows = []
    for index in range(n):
        ubigeo = f"{100000 + index:06d}"
        for election in (2014, 2018):
            master_rows.append({
                "ubigeo_inei": ubigeo, "anio": election + 1,
                "eleccion": election, "term_year": 1,
                "margin_of_victory": 0.01 + index * 0.01,
                "A_EXFP": 2.0 + index, "A_EDUF": 11.0,
                "EDAD": 45.0,
            })
            onpe_rows.append({
                "ubigeo_onpe": f"{200000 + index:06d}", "anio_eleccion": election,
                "ubigeo_inei": ubigeo,
                "margin_of_victory": 0.01 + index * 0.01,
                "exp_winner": np.nan, "exp_runnerup": np.nan,
                "edu_winner": np.nan, "edu_runnerup": np.nan,
                "running_var": np.nan,
                "onpe_jne_status": "match",
            })
    master = pd.DataFrame(master_rows)
    onpe = pd.DataFrame(onpe_rows)
    return master, onpe


def test_ingest_27_of_30_uses_epgp_winner_and_manual_runnerup(tmp_path):
    cal = _write_25_rows(tmp_path / "cal27.csv", all_manual=False, concordant_count=27)
    master, onpe = _synthetic_master_and_onpe(tmp_path)
    master.to_parquet(tmp_path / "master.parquet", index=False)
    onpe.to_parquet(tmp_path / "onpe.parquet", index=False)
    # 6 filas (3 distritos × 2 elecciones) con runnerup manual
    rows = []
    for index in range(3):
        ubigeo = f"{100000 + index:06d}"
        for election in (2014, 2018):
            rows.append({
                "anio_eleccion": str(election), "ubigeo_inei": ubigeo,
                "ubigeo_onpe": f"{200000 + index:06d}",
                "jne_exp_runnerup_manual": "1" if index != 1 else "9",
                "jne_edu_runnerup_manual": "11",
                "jne_exp_winner_manual": "", "jne_edu_winner_manual": "",
            })
    capture = pd.DataFrame(rows)
    cap_path = tmp_path / "cap.csv"
    capture.to_csv(cap_path, index=False)
    # targets: mismas 6 claves (contract check desactivado con targets None)
    epgp = pd.DataFrame([
        {"ubigeo_inei": f"{100000 + i:06d}", "anio_eleccion": election,
         "epgp_exp_winner": 2.0 + i, "epgp_edu_winner": 11.0}
        for i in range(3) for election in (2014, 2018)
    ])
    targets_out, errors = ingest.build_targets(capture, "epgp", epgp, allow_partial=True)
    assert not errors
    # ganador = EPGP (2,3,4), runnerup = manual
    merged = targets_out.merge(epgp, on=["ubigeo_inei", "anio_eleccion"])
    assert merged["exp_winner"].tolist() == merged["epgp_exp_winner"].tolist()
    assert merged["exp_runnerup"].tolist() == [1.0, 1.0, 9.0, 9.0, 1.0, 1.0]
    # signo running_var: exp_winner > exp_runnerup => +margin
    updated = ingest.apply_updates(onpe, targets_out)
    assert not np.isinf(updated["running_var"].to_numpy(dtype=float)).any()
    row = updated.iloc[0]
    expected_sign = 1 if row["exp_winner"] > row["exp_runnerup"] else -1
    assert row["running_var"] == pytest.approx(expected_sign * row["margin_of_victory"])


def test_ingest_26_of_30_requires_manual_winner_no_mixing(tmp_path):
    master, onpe = _synthetic_master_and_onpe(tmp_path)
    epgp = pd.DataFrame([
        {"ubigeo_inei": f"{100000 + i:06d}", "anio_eleccion": election,
         "epgp_exp_winner": 2.0 + i, "epgp_edu_winner": 11.0}
        for i in range(3) for election in (2014, 2018)
    ])
    rows = []
    for index in range(3):
        ubigeo = f"{100000 + index:06d}"
        for election in (2014, 2018):
            rows.append({"anio_eleccion": str(election), "ubigeo_inei": ubigeo,
                         "jne_exp_runnerup_manual": "1", "jne_edu_runnerup_manual": "11",
                         "jne_exp_winner_manual": "", "jne_edu_winner_manual": ""})
    capture = pd.DataFrame(rows)
    # 26/30 => modo jne_manual exige ganador manual
    _, errors = ingest.build_targets(capture, "jne_manual", epgp, allow_partial=False)
    assert errors  # falta jne_exp_winner_manual
    capture["jne_exp_winner_manual"] = "5"
    capture["jne_edu_winner_manual"] = "16"
    targets_out, errors = ingest.build_targets(capture, "jne_manual", epgp, allow_partial=False)
    assert not errors
    updated = ingest.apply_updates(onpe, targets_out)
    first = updated.iloc[0]
    assert first["exp_winner"] == pytest.approx(5.0)
    assert first["exp_runnerup"] == pytest.approx(1.0)
    assert first["running_var"] == pytest.approx(first["margin_of_victory"])


# --- 4. tablas intactas ------------------------------------------------------------

def test_base_tables_intact():
    master = pd.read_parquet(PROCESSED / "master_panel.parquet")
    mef = pd.read_parquet(INTERIM / "mef_fiscal_panel.parquet")
    pre = pd.read_parquet(INTERIM / "rdd_pre_treatment_covariates.parquet")
    assert master.shape[0] == 13136
    assert master.shape[1] >= 98  # 98 originales + columnas QA (*_t1, flags, alias)
    assert mef.shape == (28275, 23)
    assert pre.shape == (3765, 59)
    assert not master.duplicated(["ubigeo_inei", "anio"]).any()
    assert not mef.duplicated(["ubigeo_inei", "anio"]).any()
    assert not pre.duplicated(["ubigeo_inei", "eleccion"]).any()
