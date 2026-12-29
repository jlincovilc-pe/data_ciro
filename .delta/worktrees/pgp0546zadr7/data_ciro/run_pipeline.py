"""Orquestador único del pipeline de replicación.

Uso: python run_pipeline.py [--phase 0|1|2|3|4|all]
Cada fase ejecuta src/NN_*.py y luego sus gates pytest (tests/test_gate_N.py).
No modifica data/raw/.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
TESTS = ROOT / "tests"

REQUIRED_INPUTS = {
    1: ["data/raw/mef/pia_pim_devengado_2011_2022.csv"],
    2: ["data/raw/onpe/erm2014_municipal_distrital.zip",
        "data/raw/onpe/erm2018_municipal_distrital.zip"],
    3: ["data/raw/renamu/renamu_2022.zip"],
}

PHASES = {
    0: ("01_audit_ubigeo.py", "test_gate_0.py"),
    1: ("02_mef_budget.py", "test_gate_1.py"),
    2: ("03_electoral_rdd.py", "test_gate_2.py"),
    3: ("04_renamu_capacity.py", "test_gate_3.py"),
    4: ("05_assemble_final.py", "test_gate_4.py"),
}


def _pre_phase0() -> int:
    """Build the derived UBIGEO catalogue + ONPE<->INEI equivalence before phases."""
    for script in ("00_build_ubigeo_catalog.py", "00b_build_reniec_inei_equivalence.py"):
        path = SRC / script
        if path.is_file():
            print(f"[PRE] ejecutando {script}")
            rc = subprocess.call([sys.executable, str(path)])
            if rc != 0:
                return rc
    return 0


def run_phase(number: int) -> int:
    script, test = PHASES[number]
    src = SRC / script
    missing = [p for p in REQUIRED_INPUTS.get(number, []) if not (ROOT / p).is_file()]
    if missing:
        print(f"[FASE {number}] PENDIENTE_INSUMOS: falta {', '.join(missing)}")
        return 2
    if not src.is_file():
        print(f"[FASE {number}] falta {src} (pendiente de insumos en data/raw/)")
        return 2
    print(f"[FASE {number}] ejecutando {src.name}")
    rc = subprocess.call([sys.executable, str(src)])
    if rc != 0:
        print(f"[FASE {number}] fallo el script (rc={rc})")
        return rc
    print(f"[FASE {number}] gate: {test}")
    return subprocess.call([sys.executable, "-m", "pytest", "-q", str(TESTS / test)], cwd=ROOT)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", default="all", help="0|1|2|3|4|all")
    args = parser.parse_args()
    _pre_phase0()
    numbers = list(PHASES) if args.phase == "all" else [int(args.phase)]
    worst = 0
    for number in numbers:
        rc = run_phase(number)
        worst = max(worst, rc)
        if rc != 0:
            break
    return worst


if __name__ == "__main__":
    raise SystemExit(main())
