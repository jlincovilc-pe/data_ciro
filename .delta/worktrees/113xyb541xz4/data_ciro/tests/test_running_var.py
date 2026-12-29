"""Unit tests del cálculo de running_var con fixture sintético (sin datos externos)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from importlib import import_module  # noqa: E402

mod = None
for p in ROOT.glob("src/03_*.py"):
    spec = __import__("importlib.util").util.spec_from_file_location("phase2", p)
    mod = __import__("importlib.util").util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    break


def test_running_var_sign():
    m = pd.Series([0.20, 0.10, 0.30, 0.05, 0.40])
    ew = pd.Series([10.0, 5.0, 5.0, 8.0, np.nan])
    er = pd.Series([5.0, 10.0, 5.0, 8.0, 2.0])
    rv = mod.compute_running_var(m, ew, er)
    # 1) more-experienced WON -> positive margin
    assert rv.iloc[0] == pytest.approx(0.20)
    # 2) more-experienced LOST -> negative margin
    assert rv.iloc[1] == pytest.approx(-0.10)
    # 3) tie in experience -> NaN
    assert np.isnan(rv.iloc[2])
    # 4) tie (same value) -> NaN
    assert np.isnan(rv.iloc[3])
    # 5) missing experience -> NaN
    assert np.isnan(rv.iloc[4])
