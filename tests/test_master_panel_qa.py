"""Contratos QA del panel real; todas las escrituras usan tmp_path."""
from __future__ import annotations

import hashlib
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from common import INTERIM, PROCESSED, REPORTS
from qa_master_panel import (
    FLAG_COLUMNS,
    NUMERIC_T1_COLUMNS,
    ORIGINAL_PANEL_COLUMNS,
    QA_COLUMNS,
    T1_SOURCES,
    add_qa_columns,
)
import export_rdd_collection as collection
import ingest_rdd_cvs as ingest

ROOT = Path(__file__).resolve().parents[1]
MASTER = PROCESSED / "master_panel.parquet"
CSV = PROCESSED / "master_panel.csv"
ONPE = INTERIM / "onpe_district_margins.parquet"
AUDIT = REPORTS / "audit_fase0.json"
KEYS = ["ubigeo_inei", "eleccion"]
EXPECTED_GIRADO = {
    ("040411", 2016), ("051011", 2022), ("060109", 2015),
    ("200402", 2020), ("210406", 2022), ("230104", 2019),
}


@pytest.fixture(scope="module")
def panel():
    if not MASTER.is_file():
        pytest.skip("Falta master_panel.parquet")
    return pd.read_parquet(MASTER)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_shape_keys_and_all_original_columns(panel):
    assert len(ORIGINAL_PANEL_COLUMNS) == 98
    assert len(QA_COLUMNS) == 20
    assert panel.shape == (13136, 118)
    assert panel.columns[:98].tolist() == ORIGINAL_PANEL_COLUMNS
    assert panel.columns[-20:].tolist() == QA_COLUMNS
    assert not panel.duplicated(["ubigeo_inei", "anio"]).any()
    assert panel["ubigeo_inei"].str.fullmatch(r"\d{6}").all()
    assert panel["term_year"].value_counts().to_dict() == {1: 3284, 2: 3284, 3: 3284, 4: 3284}


def test_fiscal_invariants(panel):
    assert panel["devengado_total_nom"].le(panel["pim_total_nom"] + 1e-6).all()
    for prefix in ("pim", "devengado"):
        components = panel[[
            f"{prefix}_ro_nom", f"{prefix}_rdr_nom",
            f"{prefix}_canon_nom", f"{prefix}_foncomun_nom",
        ]].sum(axis=1)
        assert components.le(panel[f"{prefix}_total_nom"] + 1e-6).all()


def test_t1_is_complete_nonnegative_and_constant_within_mandate(panel):
    assert not panel[list(T1_SOURCES)].isna().any().any()
    assert panel[NUMERIC_T1_COLUMNS].ge(0).all().all()
    assert panel.groupby(KEYS)[list(T1_SOURCES)].nunique().eq(1).all().all()
    assert not panel["mayor_exp_cat_t1"].eq("baja").any()
    first = panel.loc[panel["term_year"].eq(1)].set_index(KEYS)
    for target, source in T1_SOURCES.items():
        if target == "mayor_exp_cat_t1":
            continue
        pd.testing.assert_series_equal(
            panel.loc[panel["term_year"].eq(1), target].reset_index(drop=True),
            first[source].reset_index(drop=True),
            check_names=False,
        )
    t1 = panel.loc[panel["term_year"].eq(1)]
    assert t1["A_EXFP"].notna().all() and t1["A_EXFP"].ge(0).all()


def test_experience_and_age_flags_capture_source_anomalies(panel):
    assert int(panel["flag_exfp_neg_or_jump"].sum()) == 51
    assert panel.loc[panel["flag_exfp_neg_or_jump"]].groupby(KEYS).ngroups == 30
    negative_districts = set(panel.loc[panel["A_EXFP"].lt(0), "ubigeo_inei"])
    assert negative_districts == {"030415", "050113", "080504", "120606", "140206"}
    assert panel.loc[panel["ubigeo_inei"].isin(negative_districts), "flag_exfp_neg_or_jump"].any()
    assert int(panel["flag_exfp_missing_post_t1"].sum()) == 111
    assert panel.loc[panel["flag_exfp_missing_post_t1"], "ubigeo_inei"].nunique() == 37
    assert int(panel["flag_edad_jump"].sum()) == 69
    assert panel.loc[panel["flag_edad_jump"]].groupby(KEYS).ngroups == 39
    quinuabamba = panel["ubigeo_inei"].eq("021604") & panel["anio"].between(2020, 2022)
    assert panel.loc[quinuabamba, "flag_edad_jump"].all()
    assert panel.loc[
        panel["ubigeo_inei"].eq("021604") & panel["eleccion"].eq(2018), "EDAD"
    ].tolist() == [37, 58, 79, 100]


def test_categorical_change_flags_and_known_districts(panel):
    assert int(panel["flag_eduf_change"].sum()) == 1
    assert panel.loc[panel["flag_eduf_change"], ["ubigeo_inei", "anio"]].to_dict("records") == [
        {"ubigeo_inei": "050902", "anio": 2018}
    ]
    assert int(panel["flag_univ_prof_change"].sum()) == 26
    assert panel.loc[panel["flag_univ_prof_change"]].groupby(KEYS).ngroups == 10
    for ubigeo, year in (("050902", 2018), ("150609", 2020)):
        selected = panel["ubigeo_inei"].eq(ubigeo) & panel["anio"].eq(year)
        assert panel.loc[selected, "flag_univ_prof_change"].all()
    assert int(panel["flag_zon_change"].sum()) == 7
    assert panel.loc[panel["flag_zon_change"]].groupby(KEYS).ngroups == 3
    assert panel[FLAG_COLUMNS].notna().all().all()


def test_girado_tolerance_and_renamu_missing(panel):
    flagged = panel.loc[panel["flag_girado_gt_devengado"]]
    assert set(zip(flagged["ubigeo_inei"], flagged["anio"])) == EXPECTED_GIRADO
    assert len(flagged) == 6
    raw = panel["girado_total_nom"].gt(panel["devengado_total_nom"])
    assert int(raw.sum()) == 8
    assert set(zip(panel.loc[raw & ~panel["flag_girado_gt_devengado"], "ubigeo_inei"],
                   panel.loc[raw & ~panel["flag_girado_gt_devengado"], "anio"])) == {
        ("021405", 2019), ("090302", 2015)
    }
    missing = panel.loc[panel["flag_renamu_missing"]]
    assert missing.groupby("anio")["ubigeo_inei"].nunique().to_dict() == {2019: 2, 2022: 79}
    assert set(missing.loc[missing["anio"].eq(2019), "ubigeo_inei"]) == {"151031", "151032"}


def test_locacion_vintage_and_log_aliases(panel):
    locacion = panel.groupby("anio")["personal_locacion_servicios"].apply(lambda x: x.isna().mean())
    assert locacion.loc[2015:2018].eq(0).all()
    assert locacion.loc[2019:2022].eq(1).all()
    assert (panel["Logit_PBI_DIST"] - np.log10(panel["PBI_DIST"])).abs().max() < 1e-12
    assert (panel["Logit_EPGP"] - np.log(panel["EPGP"] / (1 - panel["EPGP"]))).abs().max() < 1e-12
    pd.testing.assert_series_equal(panel["log10_pbi_dist"], panel["Logit_PBI_DIST"], check_names=False)
    pd.testing.assert_series_equal(panel["PROVINCIAS"], panel["PROVINICIAS"], check_names=False)
    assert panel["distrito_label"].eq(panel["DISTRITOS"].str.replace("_", " ", regex=False)).all()


def test_qa_function_preserves_every_input_value(panel):
    original = panel[ORIGINAL_PANEL_COLUMNS].copy(deep=True)
    result = add_qa_columns(original)
    pd.testing.assert_frame_equal(result[ORIGINAL_PANEL_COLUMNS], original)
    pd.testing.assert_frame_equal(result, panel)


def test_csv_matches_parquet_and_keeps_six_digit_codes(panel):
    csv = pd.read_csv(CSV, dtype=str)
    assert csv.shape == panel.shape
    assert csv.columns.tolist() == panel.columns.tolist()
    assert csv["ubigeo_inei"].str.fullmatch(r"\d{6}").all()
    for column in panel.columns:
        if pd.api.types.is_numeric_dtype(panel[column]) and not pd.api.types.is_bool_dtype(panel[column]):
            np.testing.assert_allclose(
                pd.to_numeric(csv[column], errors="coerce"),
                pd.to_numeric(panel[column], errors="coerce"),
                rtol=1e-12, atol=1e-12, equal_nan=True,
                err_msg=column,
            )
        else:
            pd.testing.assert_series_equal(
                csv[column].fillna("<NA>").astype("string"),
                panel[column].fillna("<NA>").astype("string").reset_index(drop=True),
                check_names=False,
            )
    codes = pd.read_csv(CSV, dtype=str, usecols=["ubigeo_inei"])["ubigeo_inei"]
    assert codes.str.len().eq(6).all()


def test_gate0_and_ingest_use_verified_t1_values(panel):
    gate = collection._gate0_attributes(panel)
    resolved = ingest.resolve_missing(panel)
    assert len(gate) == len(resolved) == 3284
    assert gate["term_year"].eq(1).all()
    first = panel.loc[panel["term_year"].eq(1), [*KEYS, "A_EXFP", "A_EDUF"]].rename(
        columns={"eleccion": "anio_eleccion"}
    )
    merged = resolved.merge(first, on=["ubigeo_inei", "anio_eleccion"], validate="one_to_one")
    assert merged["epgp_exp_winner"].equals(merged["A_EXFP"])
    assert merged["epgp_edu_winner"].equals(merged["A_EDUF"])


def test_rdd_temporal_and_denominator_guards():
    script = ROOT / "src" / "06_rdd_analysis.py"
    spec = importlib.util.spec_from_file_location("qa_rdd_analysis", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert "/ pre_personal_total" in script.read_text(encoding="utf-8")
    assert "/ planilla_homogeneo" not in script.read_text(encoding="utf-8")
    assert "/ personal_planilla_homogeneo" not in script.read_text(encoding="utf-8")
    frame = pd.DataFrame({
        "personal_locacion_servicios": [1, 2, 3],
        "anio": [2018, 2019, 2022],
        "term_year": [4, 1, 4],
    })
    assert module.outcome_sample(frame, "personal_locacion_servicios")["anio"].tolist() == [2018]
    mandate = pd.DataFrame({
        "personal_locacion_servicios": [10, 20],
        "anio_eleccion": [2014, 2018],
    })
    assert module.outcome_sample(mandate, "personal_locacion_servicios")["anio_eleccion"].tolist() == [2014]


def test_dry_run_preserves_protected_inputs_and_audit_hash(tmp_path):
    before_onpe = sha256(ONPE)
    before_audit = hashlib.md5(AUDIT.read_bytes()).hexdigest()
    capture_path = INTERIM / "rdd_collection" / "capture_lote1_bw05.csv"
    calibration_path = INTERIM / "rdd_collection" / "calibration_sample_30_winners.csv"
    if capture_path.is_file() and calibration_path.is_file():
        code = ingest.main(["--dry-run"])
    else:
        # El snapshot puede omitir plantillas vacías ignoradas: simula ese mismo
        # estado en tmp_path sin crear/modificar archivos prohibidos en data/.
        capture = collection.build_capture_lote1()
        capture_path = tmp_path / "capture_lote1_bw05.csv"
        capture.to_csv(capture_path, index=False)
        calibration_path = tmp_path / "calibration_sample_30_winners.csv"
        calibration = pd.DataFrame({
            "anio_eleccion": ["2014"] * 15 + ["2018"] * 15,
            "ubigeo_inei": [f"{index:06d}" for index in range(30)],
            "ubigeo_onpe": [f"{index + 100:06d}" for index in range(30)],
        })
        for column in collection.AUDIT_COLUMNS:
            calibration[column] = ""
        calibration.to_csv(calibration_path, index=False)
        code = ingest.run(calibration_path, capture_path, dry_run=True)
    assert code == 0
    assert sha256(ONPE) == before_onpe
    assert hashlib.md5(AUDIT.read_bytes()).hexdigest() == "5b804f82c853b37b211234da04c98915" == before_audit
