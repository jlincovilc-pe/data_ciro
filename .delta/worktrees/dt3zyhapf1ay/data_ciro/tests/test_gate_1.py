"""Gate 1 — MEF ejecución presupuestal municipal (PIA/PIM/Devengado, 2012–2026)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from common import INTERIM, RAW, REPORTS  # noqa: E402

MEF_ZIPS = list((ROOT / "data" / "raw" / "mef").glob("comparativo_gastos_*.zip"))


def _panel():
    path = INTERIM / "mef_fiscal_panel.parquet"
    if not path.is_file():
        pytest.skip("Fase 1 no ejecutada: corre python3 run_pipeline.py --phase 1")
    return pd.read_parquet(path)


@pytest.mark.skipif(not MEF_ZIPS, reason="PENDIENTE_INSUMOS: data/raw/mef/comparativo_gastos_*.zip")
def test_gate1_mef_panel():
    df = _panel()
    assert {"ubigeo_inei", "anio"} <= set(df.columns)
    # unique key
    assert df.duplicated(["ubigeo_inei", "anio"]).sum() == 0
    # ubigeo 6-digit INEI standard
    assert df["ubigeo_inei"].astype(str).str.len().eq(6).all()
    assert df["ubigeo_inei"].astype(str).str.fullmatch(r"\d{6}").all()
    # key columns exist
    need = ["pia_total_nom", "pim_total_nom", "certificado_total_nom", "comprometido_total_nom",
            "devengado_total_nom", "girado_total_nom", "pia_corriente_nom", "pim_corriente_nom",
            "devengado_corriente_nom", "pia_capital_nom", "pim_capital_nom",
            "devengado_capital_nom", "exec_rate_capital",
            "pim_canon_nom", "devengado_canon_nom", "pim_foncomun_nom", "devengado_foncomun_nom",
            "pim_ro_nom", "devengado_ro_nom"]
    for c in need:
        assert c in df.columns, f"falta columna {c}"
    # non-negativity of PIA/PIM
    for c in ["pia_total_nom", "pim_total_nom", "pia_corriente_nom", "pim_corriente_nom",
              "pia_capital_nom", "pim_capital_nom"]:
        assert (df[c] >= 0).all(), f"{c} tiene negativos"
    # reconciliation: corriente + capital <= total (deuda=7 may add) within tolerance
    lhs = df["devengado_corriente_nom"] + df["devengado_capital_nom"]
    assert (lhs <= df["devengado_total_nom"] + 1e-6).all()
    # exec_rate_capital: NaN when pim_capital<=0 else ratio
    sub = df.loc[df["pim_capital_nom"] > 0]
    assert np.allclose(sub["exec_rate_capital"],
                       sub["devengado_capital_nom"] / sub["pim_capital_nom"])
    assert df.loc[df["pim_capital_nom"] <= 0, "exec_rate_capital"].isna().all()
    # coverage vs the 1642 panel districts
    panel = pd.read_parquet(INTERIM / "panel_2015_2022_norm.parquet")
    ub = set(panel["UBIGEO"].dropna().astype(str))
    in_panel_years = df.loc[df["anio"].between(2015, 2022)]
    have = set(in_panel_years["ubigeo_inei"].astype(str))
    cov = len(ub & have) / len(ub)
    assert cov >= 0.99, f"cobertura MEF vs panel = {cov:.3f}"
    # report file
    assert (REPORTS / "mef_anomalies.csv").is_file()
    assert (REPORTS / "mef_excluded_units.csv").is_file()
