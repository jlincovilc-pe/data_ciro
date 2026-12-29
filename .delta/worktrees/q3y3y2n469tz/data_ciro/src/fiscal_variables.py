"""Transformaciones fiscales comunes al panel maestro y al RDD.

Los importes reales están en soles constantes de 2021. Las razones solo se
calculan con denominador estrictamente positivo y los logaritmos son ln(x),
no log1p: un valor cero, negativo o ausente queda NaN.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


REAL_COLUMNS = {
    "pia_total_nom": "pia_total_real",
    "pim_total_nom": "pim_total_real",
    "devengado_total_nom": "devengado_total_real",
    "pia_capital_nom": "pia_capital_real",
    "pim_capital_nom": "pim_capital_real",
    "devengado_capital_nom": "devengado_capital_real",
    "pim_canon_nom": "pim_canon_real",
    "devengado_canon_nom": "devengado_canon_real",
    "pim_foncomun_nom": "pim_foncomun_real",
    "devengado_foncomun_nom": "devengado_foncomun_real",
    "pim_ro_nom": "pim_ro_real",
    "devengado_ro_nom": "devengado_ro_real",
    "pim_rdr_nom": "pim_rdr_real",
    "devengado_rdr_nom": "devengado_rdr_real",
}

LOG_BASES = ("pia_capital_real", "pim_capital_real", "devengado_capital_real")


def add_real_columns(mef: pd.DataFrame, ipc_path: Path) -> pd.DataFrame:
    """Deflacta todas las series nominales disponibles, sin modificar el input."""
    out = mef.copy()
    out["anio"] = pd.to_numeric(out["anio"]).astype(int)
    ipc = pd.read_csv(ipc_path, usecols=["anio", "ipc"])
    ipc["anio"] = pd.to_numeric(ipc["anio"]).astype(int)
    if ipc["anio"].duplicated().any() or (ipc["ipc"] <= 0).any():
        raise ValueError("IPC debe ser positivo y único por año")
    out = out.merge(ipc, on="anio", how="left", validate="many_to_one")
    if out["ipc"].isna().any():
        missing = sorted(out.loc[out["ipc"].isna(), "anio"].unique())
        raise ValueError(f"Faltan IPC para los años: {missing}")
    for nominal, real in REAL_COLUMNS.items():
        if nominal in out.columns:
            out[real] = out[nominal] / out["ipc"] * 100.0
    return out.drop(columns="ipc")


def safe_ratio(numerator: pd.Series, denominator: pd.Series) -> pd.Series:
    """División con NaN cuando el denominador es cero, negativo o ausente."""
    return numerator / denominator.where(denominator > 0)


def positive_log(values: pd.Series) -> pd.Series:
    """Logaritmo natural solo para x > 0; nunca produce -inf por ceros."""
    return np.log(values.where(values > 0))


def add_derived_fiscal_variables(panel: pd.DataFrame) -> pd.DataFrame:
    """Añade razones y logs con reglas explícitas para ceros y faltantes."""
    out = panel.copy()
    out["pim_to_pia_capital"] = safe_ratio(out["pim_capital_real"], out["pia_capital_real"])
    out["exec_rate_total"] = safe_ratio(out["devengado_total_real"], out["pim_total_real"])
    for base in LOG_BASES:
        out[f"log_{base}"] = positive_log(out[base])
    # Log-ratio de revisión presupuestal: ln(PIM) - ln(PIA), NaN si alguno <= 0.
    out["log_pim_to_pia_capital"] = out["log_pim_capital_real"] - out["log_pia_capital_real"]
    return out
