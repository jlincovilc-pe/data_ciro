"""Plantilla de gate 3 — capacidad administrativa RENAMU."""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from common import INTERIM, REPORTS  # noqa: E402

RENAMU_RAW = ROOT / "data" / "raw" / "renamu"


def test_gate3_renamu_outputs():
    if not any(RENAMU_RAW.glob("renamu_*.zip")):
        pytest.skip("PENDIENTE_INSUMOS: data/raw/renamu/renamu_2015..2022.zip")
    path = INTERIM / "renamu_capacity.parquet"
    if not path.is_file():
        pytest.skip("Fase 3 no ejecutada: corre python3 run_pipeline.py --phase 3")
    df = pd.read_parquet(path)
    assert {"UBIGEO", "anio"} <= set(df.columns)
    assert df["UBIGEO"].astype(str).str.len().eq(6).all()
    assert df.duplicated(["UBIGEO", "anio"]).sum() == 0
    assert df["anio"].between(2015, 2023).all()
    # expected staff-count variables present wherever the year was extractable
    staff = [c for c in ("personal_total", "personal_directivos", "personal_profesional", "personal_tecnico") if c in df.columns]
    assert len(staff) >= 1
    # no negative staff counts; missing reported separately
    for col in staff:
        vals = pd.to_numeric(df[col], errors="coerce").dropna()
        assert (vals >= 0).all(), f"{col} has negative values"
    mt = pd.read_csv(REPORTS / "renamu_missing_by_year.csv")
    assert {"anio", "variable", "missing_rate"} <= set(mt.columns)
    assert (mt["missing_rate"] >= 0).all() and (mt["missing_rate"] <= 1).all()
    # homogeneous payroll series: locacion exists only in survey years 2015-2019
    assert "personal_planilla_homogeneo" in df.columns
    assert "personal_locacion_servicios" in df.columns
    early = df[df["anio_referencia"] <= 2018]
    later = df[df["anio_referencia"] >= 2019]
    assert early["personal_locacion_servicios"].notna().mean() > 0.99
    assert later["personal_locacion_servicios"].isna().all()
    # no artificial 2019->2020 drop: median planilla homogeneo close across the break
    m2018 = df.loc[df["anio_referencia"] == 2018, "personal_planilla_homogeneo"].median()
    m2019 = df.loc[df["anio_referencia"] == 2019, "personal_planilla_homogeneo"].median()
    assert abs(m2019 - m2018) <= 0.5 * max(m2018, 1), f"salto persiste: {m2018} -> {m2019}"
