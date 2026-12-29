"""Pruebas sinteticas para el RDD; no leen ni escriben datos del proyecto."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
SPEC = importlib.util.spec_from_file_location(
    "rdd_analysis_phase6", ROOT / "src" / "06_rdd_analysis.py"
)
rdd = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(rdd)


@pytest.fixture
def signed_elections() -> pd.DataFrame:
    """2010 -> 2014 -> 2018: incumbente gana, queda segundo o sale del top 2."""
    rows = [
        ("000001", 2010, "A", "B", 0.10, "no_jne_year"),
        ("000001", 2014, "A", "B", 0.20, "match"),
        ("000001", 2018, "C", "A", 0.15, "match"),
        ("000002", 2010, "B", "C", 0.10, "no_jne_year"),
        ("000002", 2014, "C", "D", 0.12, "mismatch"),
        ("000002", 2018, "B", "C", 0.08, "match"),
        ("000003", 2014, "A", "B", 0.14, "jne_missing"),
        ("000003", 2018, "B", "A", 0.25, "mismatch"),
    ]
    return pd.DataFrame(
        rows,
        columns=[
            "ubigeo_inei",
            "anio_eleccion",
            "partido_1ro",
            "partido_2do",
            "margin_of_victory",
            "onpe_jne_status",
        ],
    )


def test_incumbent_party_sign_treatment_and_no_duplicate_keys(signed_elections):
    result = rdd.build_incumbent_running_var(signed_elections)
    indexed = result.set_index(["ubigeo_inei", "anio_eleccion"])
    assert indexed.loc[("000001", 2014), "partido_ganador_previo"] == "A"
    assert indexed.loc[("000001", 2014), "running_var"] == pytest.approx(0.20)
    assert indexed.loc[("000001", 2014), "treated"] == 1
    assert indexed.loc[("000001", 2018), "partido_ganador_previo"] == "A"
    assert indexed.loc[("000001", 2018), "running_var"] == pytest.approx(-0.15)
    assert indexed.loc[("000001", 2018), "treated"] == 0
    # B, ganador previo de 000002, no esta en el top 2 de 2014.
    assert np.isnan(indexed.loc[("000002", 2014), "running_var"])
    assert np.isnan(indexed.loc[("000002", 2014), "treated"])
    # Sin eleccion 2010 no se infiere un ganador previo.
    assert pd.isna(indexed.loc[("000003", 2014), "partido_ganador_previo"])
    assert indexed.loc[("000003", 2018), "running_var"] == pytest.approx(-0.25)
    assert not result.duplicated(["ubigeo_inei", "anio_eleccion"]).any()
    assert len(result) == 6


def test_incumbent_party_rejects_duplicate_source_elections(signed_elections):
    duplicated = pd.concat([signed_elections, signed_elections.iloc[[1]]], ignore_index=True)
    with pytest.raises(ValueError, match="unico"):
        rdd.build_incumbent_running_var(duplicated)


def test_experience_binary_sign_and_missing_ties():
    frame = pd.DataFrame(
        {
            "ubigeo_inei": ["000001"] * 5,
            "anio_eleccion": [2014] * 5,
            "margin_of_victory": [0.20, 0.10, 0.30, 0.05, 0.40],
            "exp_winner": [1, 0, 1, 1, np.nan],
            "exp_runnerup": [0, 1, 1, 0, 0],
        }
    )
    # Las claves distrito-eleccion deben ser unicas, como en los datos reales.
    frame["ubigeo_inei"] = [f"{number:06d}" for number in range(1, 6)]
    result = rdd.build_experience_binary_running_var(frame).set_index("ubigeo_inei")
    assert result.loc["000001", "running_var"] == pytest.approx(0.20)
    assert result.loc["000001", "treated"] == 1
    assert result.loc["000002", "running_var"] == pytest.approx(-0.10)
    assert result.loc["000002", "treated"] == 0
    assert np.isnan(result.loc["000003", "running_var"])
    assert np.isnan(result.loc["000003", "treated"])
    assert result.loc["000004", "running_var"] == pytest.approx(0.05)
    assert np.isnan(result.loc["000005", "running_var"])


def test_estimation_sample_mef_never_drops_renamu_2022_attrition():
    frame = pd.DataFrame(
        {
            "exec_rate_capital": [0.5, 0.6],
            "running_var": [-0.01, 0.01],
            "ubigeo_inei": ["000001", "000002"],
            "personal_planilla_homogeneo": [np.nan, 100.0],
            "missing_renamu_2022": [1, 0],
        }
    )
    assert rdd.RENAMU_ATTENTION_2022_FLAG is True
    assert "exec_rate_capital" in rdd.MEF_OUTCOMES
    sample = rdd._estimation_sample(
        frame, "exec_rate_capital", "running_var", "ubigeo_inei", 0.0, None
    )
    assert sample["ubigeo_inei"].tolist() == ["000001", "000002"]


def test_outcome_sample_renamu_guard_cannot_filter_mef_rows():
    frame = pd.DataFrame(
        {
            "anio": [2022, 2022],
            "exec_rate_capital": [0.5, 0.6],
            "running_var": [-0.01, 0.01],
            "personal_planilla_homogeneo": [np.nan, 100.0],
            "missing_renamu_2022": [1, 0],
        }
    )
    for preserve_flag in (True, False):
        sample = rdd.outcome_sample(
            frame,
            "exec_rate_capital",
            preserve_mef_despite_renamu_attrition=preserve_flag,
        )
        assert len(sample) == 2
        assert sample["missing_renamu_2022"].tolist() == [1, 0]
    sensitivity = rdd.outcome_sample(frame, "exec_rate_capital", exclude_2022=True)
    assert sensitivity.empty


def test_renamu_attrition_balance_uses_indicator_without_filtering_elections():
    elections = pd.DataFrame(
        {
            "ubigeo_inei": ["000001", "000002"],
            "anio_eleccion": [2018, 2018],
            "running_var": [-0.01, 0.01],
            "onpe_jne_status": ["match", "match"],
        }
    )
    pre = pd.DataFrame(
        {"ubigeo_inei": ["000001", "000002"], "eleccion": [2018, 2018]}
    )
    panel = pd.DataFrame(
        {
            "ubigeo_inei": ["000001", "000002"],
            "eleccion": [2018, 2018],
            "anio": [2022, 2022],
            "personal_planilla_homogeneo": [np.nan, 100.0],
        }
    )
    _, balance = rdd.run_validity(elections, pre, panel)
    attrition = balance.loc[balance["covariate"].eq("missing_renamu_2022")]
    assert set(attrition["election"]) == {"2018", "pooled"}
    assert set(attrition["measure"]) == {"renamu_2022_nonresponse"}
    assert attrition["n_nonresponse"].eq(1).all()
    assert attrition["n"].eq(2).all()


def test_experience_modes_warn_when_cv_experience_is_unavailable():
    frame = pd.DataFrame(
        {
            "ubigeo_inei": ["000001"],
            "anio_eleccion": [2014],
            "margin_of_victory": [0.20],
            "exp_winner": [np.nan],
            "exp_runnerup": [np.nan],
        }
    )
    with pytest.raises(ValueError, match="CVs JNE"):
        rdd.build_experience_running_var(frame)


def test_rdrobust_recovers_known_positive_jump():
    rng = np.random.default_rng(20261023)
    x = rng.uniform(-0.20, 0.20, 600)
    y = 0.40 + 0.25 * x + 0.10 * (x >= 0) + rng.normal(0, 0.012, len(x))
    frame = pd.DataFrame({"running_var": x, "outcome": y})
    result = rdd.run_rdd_estimate(frame, "outcome", bandwidth=0.15)
    assert result["status"] == "OK"
    assert result["estimate"] == pytest.approx(0.10, abs=0.025)
    assert result["estimate_bc"] > 0
    assert result["kernel"] == "triangular"
    assert result["bandwidth"] == pytest.approx(0.15)
    # La interfaz posicional y=, x= usa exactamente el mismo estimador.
    positional = rdd.run_rdd_estimate(y, x, bandwidth=0.15)
    assert positional["estimate"] == pytest.approx(result["estimate"])


def test_rdrobust_smooth_placebo_has_no_jump():
    rng = np.random.default_rng(9182)
    x = rng.uniform(-0.20, 0.20, 600)
    y = 0.25 + 0.4 * x + 0.15 * x**2 + rng.normal(0, 0.01, len(x))
    result = rdd.run_rdd_estimate(y, x, cutoff=0.03, bandwidth=0.12)
    assert result["status"] == "OK"
    assert result["estimate"] == pytest.approx(0.0, abs=0.02)
    assert result["cutoff"] == pytest.approx(0.03)


def test_rdd_uses_district_cluster_when_supplied():
    rng = np.random.default_rng(92)
    x = np.tile(rng.uniform(-0.15, 0.15, 50), 2)
    districts = np.repeat([f"{i:06d}" for i in range(50)], 2)
    y = 0.2 * x + 0.10 * (x >= 0) + rng.normal(0, 0.02, len(x))
    frame = pd.DataFrame({"running_var": x, "outcome": y, "ubigeo_inei": districts})
    result = rdd.run_rdd_estimate(
        frame, "outcome", cluster="ubigeo_inei", bandwidth=0.12
    )
    assert result["status"] == "OK"
    assert result["vce"] == "cr1"
    assert result["n_clusters"] == frame.loc[
        frame["running_var"].abs() <= 0.12, "ubigeo_inei"
    ].nunique()


def test_onpe_jne_filter_removes_only_mismatch(signed_elections):
    filtered = rdd.filter_onpe_jne(signed_elections, exclude_mismatch=True)
    assert len(filtered) == len(signed_elections) - 2
    assert not filtered["onpe_jne_status"].eq("mismatch").any()
    # match, no_jne_year y jne_missing se conservan.
    assert set(filtered["onpe_jne_status"]) == {"match", "no_jne_year", "jne_missing"}
    assert len(rdd.filter_onpe_jne(signed_elections, exclude_mismatch=False)) == len(
        signed_elections
    )


def test_missing_outcomes_are_reported_not_invented():
    availability = rdd.outcome_availability(["exec_rate_capital"], "incumbent_party")
    statuses = availability.set_index("outcome")["status"]
    assert statuses["exec_rate_capital"] == "DISPONIBLE"
    assert statuses["pim_to_pia_capital"] == "NO_DISPONIBLE"
    assert statuses["exec_rate_total"] == "NO_DISPONIBLE"
    frame = pd.DataFrame(
        {"ubigeo_inei": ["000001"], "anio_eleccion": [2014], "running_var": [0.1]}
    )
    mandate, term = rdd.run_outcome_models(frame, frame)
    assert mandate.set_index("outcome").loc["log_pim_capital_real", "status"] == "NO_DISPONIBLE"
    assert mandate.set_index("outcome").loc["exec_rate_total", "status"] == "NO_DISPONIBLE"
    assert term.empty


def test_mandate_means_and_exclude_2022_recompute_remaining_years():
    elections = pd.DataFrame(
        {
            "ubigeo_inei": ["000001"],
            "anio_eleccion": [2018],
            "running_var": [0.1],
        }
    )
    panel = pd.DataFrame(
        {
            "ubigeo_inei": ["000001"] * 4,
            "eleccion": [2018] * 4,
            "anio": [2019, 2020, 2021, 2022],
            "term_year": [1, 2, 3, 4],
            "exec_rate_capital": [1.0, 2.0, 3.0, 100.0],
            "personal_locacion_servicios": [10.0, 11.0, 12.0, 13.0],
        }
    )
    mandate, term = rdd.assemble_analysis_data(elections, panel)
    assert mandate["exec_rate_capital"].iloc[0] == pytest.approx(26.5)
    restricted = rdd.outcome_sample(mandate, "exec_rate_capital", exclude_2022=True)
    assert restricted["exec_rate_capital"].iloc[0] == pytest.approx(2.0)
    assert len(restricted) == 1
    fourth_year = rdd.outcome_sample(
        term, "exec_rate_capital", term_year=4, exclude_2022=True
    )
    assert fourth_year.empty
    assert mandate["personal_locacion_servicios"].isna().all()
    assert term["personal_locacion_servicios"].isna().all()


def test_capacity_split_uses_only_pre_election_reference():
    frame = pd.DataFrame(
        {
            "anio_eleccion": [2014, 2014, 2018, 2018],
            "pre_personal_planilla_homogeneo": [10, 30, 20, 40],
            "pre_personal_total": [20, 60, 40, 80],
            "pre_personal_profesional": [2, 12, 4, 20],
            "pre_personal_directivos": [2, 6, 4, 4],
        }
    )
    enriched, thresholds = rdd.add_capacity_splits(frame)
    assert list(enriched["capacity_pre_personal_planilla_homogeneo"]) == [
        "low", "high", "low", "high"
    ]
    assert list(enriched["capacity_pre_share_profesional_directivo"]) == [
        "low", "high", "low", "high"
    ]
    share_row = thresholds.loc[
        thresholds["capacity_measure"].eq("pre_share_profesional_directivo")
    ].iloc[0]
    assert "/ pre_personal_total" in share_row["source"]
    assert thresholds["status"].eq("OK").all()


def test_national_vs_regional_is_an_explicit_unavailable_stub(capsys):
    assert rdd.main(["--mode", "national_vs_regional"]) == 2
    assert capsys.readouterr().out.strip() == (
        "NO_DISPONIBLE: TIPO_AGRUPACION no persistida en onpe_district_margins.parquet"
    )


def test_incumbent_pipeline_in_memory_with_missing_outcomes(tmp_path):
    """Mini integracion del entry point publico, sin ejecutar el CLI del repo real."""
    rng = np.random.default_rng(551)
    districts = [f"{number:06d}" for number in range(1, 37)]
    rows = []
    panel_rows = []
    for number, ubigeo in enumerate(districts):
        for election in (2010, 2014, 2018):
            # A gana en 2010 y es primero/segundo despues segun el distrito.
            incumbent_wins = number % 2 == 0
            first = "A" if election == 2010 or incumbent_wins else "B"
            second = "B" if election == 2010 or incumbent_wins else "A"
            margin = rng.uniform(0.005, 0.12)
            rows.append(
                {
                    "ubigeo_inei": ubigeo,
                    "anio_eleccion": election,
                    "partido_1ro": first,
                    "partido_2do": second,
                    "margin_of_victory": margin,
                    "onpe_jne_status": "mismatch" if number == 0 and election != 2010 else "match",
                }
            )
            if election != 2010:
                score = margin if incumbent_wins else -margin
                for term_year in range(1, 5):
                    panel_rows.append(
                        {
                            "ubigeo_inei": ubigeo,
                            "eleccion": election,
                            "anio": election + term_year,
                            "term_year": term_year,
                            "exec_rate_capital": 0.5 + 0.1 * (score >= 0) + rng.normal(0, 0.02),
                        }
                    )
    onpe = pd.DataFrame(rows)
    panel = pd.DataFrame(panel_rows)
    # Locacion solo es comparable en 2015--2018, aunque haya panel 2019--2022.
    panel["personal_locacion_servicios"] = np.where(
        panel["anio"].between(2015, 2018), panel["exec_rate_capital"], 999.0
    )
    pre = panel[["ubigeo_inei", "eleccion"]].drop_duplicates().copy()
    pre["pre_personal_planilla_homogeneo"] = rng.uniform(5, 100, len(pre))
    result = rdd.run_mode_incumbent_pilot(onpe, panel, pre, reports_root=tmp_path)
    assert result == 0
    table_dir = tmp_path / "tables_2015_2022" / "incumbent_party"
    availability = pd.read_csv(table_dir / "availability.csv")
    assert availability["report_label"].eq(rdd.PILOT_LABEL).all()
    assert availability.set_index("outcome").loc["exec_rate_capital", "status"] == "DISPONIBLE"
    assert availability.set_index("outcome").loc["pim_to_pia_capital", "status"] == "NO_DISPONIBLE"
    assert availability.set_index("outcome").loc["personal_locacion_servicios", "status"] == "DISPONIBLE"
    term_results = pd.read_csv(table_dir / "main_term_year.csv")
    locacion = term_results.loc[term_results["outcome"].eq("personal_locacion_servicios")]
    assert set(locacion["term_year"]) == {1, 2, 3, 4}
    assert locacion["status"].eq("OK").all()
    # Cada term_year conserva el mandato 2014 y descarta 2019--2022.
    assert locacion["n"].eq(36).all()
    markdown = (table_dir / "main_mandate_mean.md").read_text(encoding="utf-8")
    assert rdd.PILOT_LABEL in markdown
    assert (tmp_path / "figures_2015_2022" / "incumbent_party" / "density.png").is_file()
