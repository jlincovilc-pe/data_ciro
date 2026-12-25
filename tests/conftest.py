import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from common import INTERIM, find_ubigeo_catalog  # noqa: E402


@pytest.fixture(scope="session")
def phase0():
    script = Path(__file__).resolve().parents[1] / "src" / "01_audit_ubigeo.py"
    import importlib.util

    spec = importlib.util.spec_from_file_location("phase0", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    audit = module.main(write_report=False)
    frame = pd.read_parquet(INTERIM / "panel_2015_2022_norm.parquet")
    return frame, audit
