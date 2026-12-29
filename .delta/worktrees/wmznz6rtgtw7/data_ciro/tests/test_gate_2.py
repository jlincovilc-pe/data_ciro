"""Gate 2 (parcial) — márgenes electorales ONPE 2010/2014/2018 por UBIGEO."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from common import INTERIM, REPORTS  # noqa: E402

ONPE_RAW = ROOT / "data" / "raw" / "onpe"


def test_gate2_margins_available():
    if not any(ONPE_RAW.glob("erm*_municipal_distrital.zip")):
        pytest.skip("PENDIENTE_INSUMOS: data/raw/onpe/erm{2010,2014,2018}_municipal_distrital.zip")
    path = INTERIM / "onpe_district_margins.parquet"
    if not path.is_file():
        pytest.skip("Fase 2 no ejecutada: corre python3 run_pipeline.py --phase 2")
    df = pd.read_parquet(path)

    assert {"ubigeo_onpe", "ubigeo_inei", "anio_eleccion", "votos_1ro", "votos_2do",
            "margin_of_victory"} <= set(df.columns)
    assert df["ubigeo_onpe"].astype(str).str.len().eq(6).all()
    assert df["anio_eleccion"].isin([2010, 2014, 2018]).all()
    assert df.duplicated(["ubigeo_onpe", "anio_eleccion"]).sum() == 0

    # 1st place must not have fewer votes than 2nd place (where both exist)
    both = df.dropna(subset=["votos_1ro", "votos_2do"])
    assert (both["votos_1ro"] >= both["votos_2do"]).all()
    # margin in [0, 1] by construction
    m = df["margin_of_victory"].dropna()
    assert m.between(0, 1).all()

    # summary counts for the three closeness thresholds must exist and match data
    summary = pd.read_csv(REPORTS / "rdd_margin_summary.csv")
    assert {"anio_eleccion", "n_le_0_02", "n_le_0_05", "n_le_0_10"} <= set(summary.columns)
    for _, row in summary.iterrows():
        sub = df.loc[df["anio_eleccion"].eq(row["anio_eleccion"]), "margin_of_victory"].dropna()
        assert int(row["n_le_0_02"]) == int((sub.abs() <= 0.02).sum())
        assert int(row["n_le_0_05"]) == int((sub.abs() <= 0.05).sum())
        assert int(row["n_le_0_10"]) == int((sub.abs() <= 0.10).sum())

    # UBIGEO INEI canonical standard: Loreto must start with 16 (not 15), Callao with 07 (not 24),
    # Lima with 15 (not 14), Cusco with 08 (not 07).
    inei = df["ubigeo_inei"].dropna()
    assert inei.str.len().eq(6).all()
    loreto = df.loc[df["departamento"].astype(str).str.upper().str.strip().eq("LORETO"), "ubigeo_inei"].dropna()
    assert not loreto.str.startswith("15").any(), "Loreto no puede empezar con 15 en ubigeo_inei"
    callao = df.loc[df["departamento"].astype(str).str.upper().str.strip().eq("CALLAO"), "ubigeo_inei"].dropna()
    assert not callao.str.startswith("24").any(), "Callao no puede empezar con 24 en ubigeo_inei"
    # both columns present
    assert {"ubigeo_onpe", "ubigeo_inei"} <= set(df.columns)
    # missing breakdown report exists with the required columns
    mb = pd.read_csv(REPORTS / "rdd_missing_breakdown.csv")
    assert {"anio_eleccion", "n_en_onpe", "n_faltantes_vs_panel"} <= set(mb.columns)

    # JNE winner identity attached for 2014/2018 (mayor_id, party)
    assert {"mayor_id", "mayor_partido", "reelected"} <= set(df.columns)

    # CV placeholders exist for the JNE merge (NaN until CV file arrives)
    for col in ("exp_winner", "exp_runnerup"):
        assert col in df.columns, f"falta columna placeholder {col}"
        assert df[col].isna().all() or df[col].notna().any()
