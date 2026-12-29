"""Fase 4B: financiamiento estricto, variables fiscales, deltas y auditorías."""
from __future__ import annotations

import csv
import importlib
import io
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from common import INTERIM, PROCESSED, REPORTS  # noqa: E402

mef_budget = importlib.import_module("02_mef_budget")


def test_ro_rdr_require_both_fuente_and_rubro(tmp_path):
    """Cada combinación fuente×rubro prueba que no reaparezca el antiguo `or`."""
    columns = [*mef_budget.KEEP_COLS, "PIA_2014", "PIM_2014", "DEVENGADO_2014"]
    combinations = [
        ("00", "1", 100.0, 80.0),
        ("00", "2", 999.0, 999.0),
        ("09", "1", 999.0, 999.0),
        ("09", "2", 200.0, 180.0),
        ("18", "1", 999.0, 999.0),
    ]
    path = tmp_path / "mef_sintetico.zip"
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns)
    writer.writeheader()
    for fuente, rubro, pim, dev in combinations:
        writer.writerow({
            "NIVEL_GOBIERNO": "M", "SEC_EJEC": "300001", "EJECUTORA_NOMBRE": "MUNICIPALIDAD",
            "SECTOR_NOMBRE": "", "PLIEGO_NOMBRE": "", "DEPARTAMENTO_EJECUTORA": "01",
            "PROVINCIA_EJECUTORA": "01", "DISTRITO_EJECUTORA": "01", "RUBRO": rubro,
            "FUENTE_FINANCIAMIENTO": fuente, "CATEGORIA_GASTO": "6",
            "PIA_2014": pim, "PIM_2014": pim, "DEVENGADO_2014": dev,
        })
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("mef.csv", buffer.getvalue().encode("latin1"))
    agg, audit, excluded, anomalies = {}, {}, [], {}
    mef_budget._stream_zip(path, agg, audit, excluded, anomalies)
    cell = agg[("010101", 2014)]
    assert (cell["pim_ro"], cell["dev_ro"]) == (100.0, 80.0)
    assert (cell["pim_rdr"], cell["dev_rdr"]) == (200.0, 180.0)


def test_mef_ro_rdr_cell_constraints():
    mef = pd.read_parquet(INTERIM / "mef_fiscal_panel.parquet")
    assert {"pim_rdr_nom", "devengado_rdr_nom"} <= set(mef)
    for pim, dev in (
        ("pim_ro_nom", "devengado_ro_nom"),
        ("pim_rdr_nom", "devengado_rdr_nom"),
    ):
        assert mef[[pim, dev]].notna().all().all()
        assert mef[[pim, dev]].ge(0).all().all()
        assert mef[dev].le(mef[pim] + 1e-6).all()
        assert (mef[dev] > 0).any(), f"{dev} quedó vacío"


def test_real_ratios_and_logs():
    panel = pd.read_parquet(PROCESSED / "master_panel.parquet")
    assert len(panel) == 13136
    assert not panel.duplicated(["ubigeo_inei", "anio"]).any()
    ipc = pd.read_csv(ROOT / "config" / "ipc_peru_anual.csv").set_index("anio")["ipc"]
    for nominal, real in (
        ("pim_ro_nom", "pim_ro_real"), ("devengado_ro_nom", "devengado_ro_real"),
        ("pim_rdr_nom", "pim_rdr_real"), ("devengado_rdr_nom", "devengado_rdr_real"),
    ):
        expected = panel[nominal] / panel["anio"].map(ipc) * 100.0
        np.testing.assert_allclose(panel[real], expected, rtol=1e-12, equal_nan=True)

    ratio_cases = (
        ("pim_to_pia_capital", "pim_capital_real", "pia_capital_real"),
        ("exec_rate_total", "devengado_total_real", "pim_total_real"),
    )
    for result, numerator, denominator in ratio_cases:
        valid = panel[denominator] > 0
        assert panel.loc[~valid, result].isna().all()
        np.testing.assert_allclose(
            panel.loc[valid, result], panel.loc[valid, numerator] / panel.loc[valid, denominator],
            rtol=1e-12, equal_nan=True,
        )
    audit = (REPORTS / "master_panel_audit.md").read_text(encoding="utf-8")
    derived = [r[0] for r in ratio_cases]
    for base in ("pia_capital_real", "pim_capital_real", "devengado_capital_real"):
        log = f"log_{base}"
        derived.append(log)
        valid = panel[base] > 0
        assert panel.loc[~valid, log].isna().all()
        np.testing.assert_allclose(panel.loc[valid, log], np.log(panel.loc[valid, base]), rtol=1e-12)
        n_zero = int(panel[base].eq(0).sum())
        pct_zero = n_zero / len(panel) * 100.0
        assert f"| {base} | {n_zero} | {pct_zero:.6f} |" in audit
    assert not np.isinf(panel[derived].to_numpy(dtype=float)).any()


def test_pre_election_deltas_populated_and_exact():
    pre = pd.read_parquet(INTERIM / "rdd_pre_treatment_covariates.parquet")
    assert not pre.duplicated(["ubigeo_inei", "eleccion"]).any()
    mef = pd.read_parquet(INTERIM / "mef_fiscal_panel.parquet")
    ipc = pd.read_csv(ROOT / "config" / "ipc_peru_anual.csv").set_index("anio")["ipc"]
    mef["pim_rdr_real"] = mef["pim_rdr_nom"] / mef["anio"].map(ipc) * 100.0
    mef["log_pim_capital_real"] = np.log(
        (mef["pim_capital_nom"] / mef["anio"].map(ipc) * 100.0).where(mef["pim_capital_nom"] > 0))
    mef["log_devengado_capital_real"] = np.log(
        (mef["devengado_capital_nom"] / mef["anio"].map(ipc) * 100.0).where(mef["devengado_capital_nom"] > 0))
    variables = ("exec_rate_capital", "log_pim_capital_real",
                 "log_devengado_capital_real", "pim_rdr_real")
    for election, y0, y1 in ((2014, 2012, 2014), (2018, 2015, 2018)):
        group = pre.loc[pre["eleccion"].eq(election)].set_index("ubigeo_inei")
        endpoints = mef.loc[mef["anio"].isin([y0, y1])].set_index(["ubigeo_inei", "anio"])
        for variable in variables:
            name = f"delta_{y0}_{y1}_{variable}"
            expected = (endpoints.loc[pd.IndexSlice[:, y1], variable].droplevel("anio")
                        - endpoints.loc[pd.IndexSlice[:, y0], variable].droplevel("anio"))
            np.testing.assert_allclose(group[name], expected.reindex(group.index), equal_nan=True)
            assert group[name].notna().any(), f"Delta vacío: {name}"
            assert not np.isinf(group[name].dropna()).any()

    payroll_name = "delta_2014_2018_personal_planilla_homogeneo"
    assert payroll_name in pre.loc[pre["eleccion"].eq(2018)]
    renamu = pd.read_parquet(INTERIM / "renamu_capacity.parquet")
    payroll = renamu.loc[renamu["anio_referencia"].isin([2014, 2018])].pivot(
        index="UBIGEO", columns="anio_referencia", values="personal_planilla_homogeneo")
    expected = payroll[2018] - payroll[2014]
    group = pre.loc[pre["eleccion"].eq(2018)].set_index("ubigeo_inei")
    np.testing.assert_allclose(group[payroll_name], expected.reindex(group.index), equal_nan=True)
    assert group[payroll_name].notna().any()


def test_attrition_and_epgp_audits():
    panel = pd.read_parquet(PROCESSED / "master_panel.parquet")
    attrition = pd.read_csv(REPORTS / "renamu_2022_attrition.csv")
    total = attrition.loc[attrition["seccion"].eq("total")].iloc[0]
    actual_missing = int(panel.loc[panel["anio"].eq(2022), "personal_planilla_homogeneo"].isna().sum())
    assert actual_missing == 79
    assert total["n_distritos"] == 1642
    assert total["n_missing"] == actual_missing
    departments = attrition.loc[attrition["seccion"].eq("departamento")]
    assert departments["n_distritos"].sum() == 1642
    assert departments["n_missing"].sum() == 79
    np.testing.assert_allclose(
        departments["missing_pct"], departments["n_missing"] / departments["n_distritos"] * 100.0)
    comparisons = attrition.loc[attrition["seccion"].eq("comparacion")]
    assert set(comparisons["variable"]) == {
        "margin_of_victory", "log_pim_capital_real", "exec_rate_capital"}
    assert comparisons["p_valor"].between(0, 1).all()
    assert (comparisons[["n_grupo_missing", "n_grupo_con_dato"]] > 0).all().all()

    epgp = pd.read_csv(REPORTS / "epgp_winner_cv_audit.csv").set_index("eleccion")
    assert epgp.loc["2014", "n_close_gate0"] == 361
    assert epgp.loc["2018", "n_close_gate0"] == 361
    assert epgp.loc["pooled", "n_close_gate0"] == 722
    assert epgp.loc["2018", "n_fuera_gate0"] == 9
    for col in ("A_EXFP", "A_EDUF", "EDAD", "DEN_SEN", "GEN", "PROF",
                "Experiencia", "Nivel_Instrucción"):
        assert epgp[f"n_{col}"].between(0, epgp["n_close_gate0"]).all()
        np.testing.assert_allclose(epgp[f"pct_{col}"], epgp[f"n_{col}"] / epgp["n_close_gate0"] * 100.0)
    assert epgp["n_winner_party_match"].le(epgp["n_with_mayor_id"]).all()
    np.testing.assert_allclose(
        epgp["pct_winner_party_match"],
        epgp["n_winner_party_match"] / epgp["n_with_mayor_id"] * 100.0)


def test_log_pim_to_pia_capital_defined_without_outliers_in_log():
    """Log-ratio amendment: ln(PIM/PIA) equals ln(PIM)-ln(PIA), NaN if either <= 0."""
    panel = pd.read_parquet(PROCESSED / "master_panel.parquet")
    assert "log_pim_to_pia_capital" in panel.columns
    assert len(panel) == 13136
    assert not panel.duplicated(["ubigeo_inei", "anio"]).any()
    expected = panel["log_pim_capital_real"] - panel["log_pia_capital_real"]
    np.testing.assert_allclose(
        panel["log_pim_to_pia_capital"], expected, rtol=1e-12, equal_nan=True
    )
    invalid = (panel["pim_capital_real"] <= 0) | (panel["pia_capital_real"] <= 0)
    assert panel.loc[invalid, "log_pim_to_pia_capital"].isna().all()
    assert not np.isinf(panel["log_pim_to_pia_capital"].dropna()).any()

    pre = pd.read_parquet(INTERIM / "rdd_pre_treatment_covariates.parquet")
    assert "pre_log_pim_to_pia_capital" in pre.columns
    assert pre["pre_log_pim_to_pia_capital"].notna().sum() > 0
    # pre_* es el promedio de los log-ratios anuales de la ventana MEF (no el
    # log del promedio del ratio): Jensen.
    windows = {2014: (2012, 2014), 2018: (2015, 2018)}
    for election, (y0, y1) in windows.items():
        window = panel.loc[panel["anio"].between(y0, y1)]
        expected_mean = pre.loc[pre["eleccion"].eq(election)].set_index("ubigeo_inei")
        grouped = window.groupby("ubigeo_inei")["log_pim_to_pia_capital"].mean()
        got = expected_mean["pre_log_pim_to_pia_capital"].reindex(grouped.index)
        np.testing.assert_allclose(got, grouped, rtol=1e-12, equal_nan=True)


def test_validity_balance_markdown_shows_n_effective_columns():
    """Balance MD must show n_effective_left/right (and total) next to n."""
    md = (REPORTS / "tables_2015_2022" / "incumbent_party" /
          "validity_covariate_balance.md").read_text(encoding="utf-8")
    header = md.splitlines()[4]
    for column in ("| n |", "n_effective_left", "n_effective_right", "n_effective_total"):
        assert column in header, column
    csv_balance = pd.read_csv(
        REPORTS / "tables_2015_2022" / "incumbent_party" /
        "validity_covariate_balance.csv"
    )
    assert "n_effective_total" in csv_balance.columns
    assert csv_balance["n_effective_total"].notna().sum() > 0
