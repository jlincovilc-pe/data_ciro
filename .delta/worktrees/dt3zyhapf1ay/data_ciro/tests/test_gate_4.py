"""Gate 4 — panel maestro (data/processed/master_panel.parquet)."""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from common import INTERIM, PROCESSED, REPORTS  # noqa: E402

NEEDED = [
    INTERIM / "panel_2015_2022_norm.parquet",
    INTERIM / "onpe_district_margins.parquet",
    INTERIM / "renamu_capacity.parquet",
    INTERIM / "mef_fiscal_panel.parquet",
]


def test_gate4_master_panel():
    missing = [str(p) for p in NEEDED if not p.is_file()]
    if missing:
        pytest.skip(f"PENDIENTE: faltan intermedios {missing}")
    path = PROCESSED / "master_panel.parquet"
    if not path.is_file():
        pytest.skip("Fase 4 no ejecutada: corre python3 run_pipeline.py --phase 4")
    df = pd.read_parquet(path)
    base = pd.read_parquet(INTERIM / "panel_2015_2022_norm.parquet")

    # exact row count and uniqueness
    assert len(df) == len(base) == 13136
    assert df.duplicated(["ubigeo_inei", "anio"]).sum() == 0
    # ubigeo 6 digits
    assert df["ubigeo_inei"].astype(str).str.fullmatch(r"\d{6}").all()
    # term_year in 1..4 and election mapping
    assert df["term_year"].between(1, 4).all()
    assert (df.loc[df["anio"].between(2015, 2018), "eleccion"] == 2014).all()
    assert (df.loc[df["anio"].between(2019, 2022), "eleccion"] == 2018).all()
    for y in (2015, 2016, 2017, 2018):
        assert set(df.loc[df["anio"] == y, "term_year"].unique()) == {y - 2014}
    for y in (2019, 2020, 2021, 2022):
        assert set(df.loc[df["anio"] == y, "term_year"].unique()) == {y - 2018}
    # modules present with coverage
    for col in ("personal_total", "pim_total_nom", "devengado_total_nom",
                "margin_of_victory", "mayor_id", "exec_rate_capital"):
        assert col in df.columns, f"falta {col}"
    assert df["EPGP"].notna().all()
    # audit file exists
    assert (REPORTS / "master_panel_audit.md").is_file()
    # RENAMU now covers anio 2022 via anio_referencia (survey 2023)
    cov_2022 = df.loc[df["anio"] == 2022, "personal_total"].notna().mean()
    assert cov_2022 > 0.9, f"cobertura RENAMU 2022 = {cov_2022:.3f}"
    # real (constant 2021) columns present and different from nominal where IPC != 100
    for c in ("pim_total_real", "devengado_total_real", "pim_capital_real",
              "devengado_capital_real", "pim_canon_real", "pim_foncomun_real"):
        assert c in df.columns
    s15 = df.loc[df["anio"] == 2015, ["pim_total_nom", "pim_total_real"]].dropna()
    assert (s15["pim_total_real"] > s15["pim_total_nom"]).mean() > 0.95
