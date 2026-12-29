"""Reconciliación del diagnóstico MEF devengado > pim (celda vs fila cruda)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from common import INTERIM, REPORTS  # noqa: E402


def test_mef_cell_level_dev_le_pim():
    d = pd.read_parquet(INTERIM / "mef_fiscal_panel.parquet")
    # cell-level aggregation: no devengado > pim
    assert (d["devengado_total_nom"] <= d["pim_total_nom"] + 1e-6).all()
    assert (d["devengado_capital_nom"] <= d["pim_capital_nom"] + 1e-6).all()
    # raw-row anomalies exist (the 9-14% figure) but the diagnostic documents they are row-level
    an = pd.read_csv(REPORTS / "mef_anomalies.csv")
    assert an["pct_dev_gt_pim"].max() > 0.05
    # diagnostic report exists with the required sections
    txt = (REPORTS / "mef_dev_gt_pim_diagnostic.md").read_text(encoding="utf-8")
    for k in ("filas crudas", "celda agregada", "pim_rdr_nom", "mensual"):
        assert k in txt
