#!/usr/bin/env python3
"""
io_panel.py — canonical loader and sanitiser for the Peruvian district panel (2015-2022).

Shared module for the 9-paper agenda. Enforces the three coding traps documented in the
codebook and verified by the Kosmos calibration:

  1. `PROVINICIAS` is misspelled in the source (double I). Used literally.
  2. The panel identifier is dist_id = DEPARTAMENTOS|PROVINICIAS|DISTRITOS -> exactly 1,642 units.
     `DISTRITOS` alone collides (1,525 unique); `ID_GES` (3,050 unique) is NOT a panel id.
  3. `EPGP_DICO`: 0 = Eficiente, 1 = Ineficiente. The value 1 marks LOW execution.
     `A_EXFP` carries 6 negative values (JNE convention) recoded to 0.

Expected input: TESIS_PhD2 - DICOTOMICA.xlsx, sheet DATA (13,136 rows).
"""
from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent

# The file has shipped under two spellings across machines; both are accepted.
CANDIDATE_NAMES = [
    "TESIS_PhD2 - DICOTOMICA.xlsx",
    "TESIS_PhD2_-_DICOTOMICA.xlsx",
]
SHEET = "DATA"

N_ROWS_EXPECTED = 13136
N_DISTRICTS_EXPECTED = 1642

PROF_LABELS = {1: "Salud", 2: "Sociales", 3: "Ingenierias", 4: "Educacion",
               5: "Tecnicas", 6: "Ninguno"}
REG_LABELS = {1: "Sierra", 2: "Selva", 3: "Costa"}
ZON_LABELS = {1: "Rural", 2: "Urbano"}
GEN_LABELS = {1: "Femenino", 2: "Masculino"}
GES_LABELS = {1: "Termino 2015-2018", 2: "Termino 2019-2022"}

NUMERIC_COLS = ["Años", "EPGP", "EPGP_DICO", "Logit_EPGP", "GES", "UNIV", "INST",
                "A_EDUF", "DEN_SEN", "GEN", "PROF", "ZON", "REG", "A_EXFP",
                "EDAD", "IDH_DIST", "PBI_DIST", "Logit_PBI_DIST"]


def _resolve_path(ruta: str | Path | None) -> Path:
    if ruta is not None:
        p = Path(ruta)
        if p.exists():
            return p
        raise FileNotFoundError(f"Dataset not found at {p}")
    search_dirs = [BASE, BASE.parent / "data", BASE.parent]
    for folder in search_dirs:
        for name in CANDIDATE_NAMES:
            p = folder / name
            if p.exists():
                return p
    raise FileNotFoundError(
        "Dataset not found. Place 'TESIS_PhD2 - DICOTOMICA.xlsx' in materials/data/ "
        "or next to io_panel.py."
    )


def cargar_panel(ruta: str | Path | None = None, hoja: str = SHEET,
                 strict: bool = True) -> pd.DataFrame:
    """Load the panel and build every derived variable used across the agenda."""
    path = _resolve_path(ruta)
    df = pd.read_excel(path, sheet_name=hoja)
    df = df.loc[:, [c for c in df.columns if not str(c).startswith("Unnamed")]]

    # --- Trap 1 and 2: compound panel identifier, PROVINICIAS used literally ---
    df["dist_id"] = (df["DEPARTAMENTOS"].astype(str).str.strip() + "|"
                     + df["PROVINICIAS"].astype(str).str.strip() + "|"
                     + df["DISTRITOS"].astype(str).str.strip())
    df["prov_id"] = (df["DEPARTAMENTOS"].astype(str).str.strip() + "|"
                     + df["PROVINICIAS"].astype(str).str.strip())

    for c in NUMERIC_COLS:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")

    # --- Trap 3: negative experience and the inverted dichotomy ---
    df["A_EXFP_original"] = df["A_EXFP"]
    df["A_EXFP"] = df["A_EXFP"].clip(lower=0)
    df["INEFIC"] = (df["EPGP_DICO"] == 1).astype(int)   # 1 = low execution

    # --- Derived variables ---
    df["log_PBI"] = np.log(df["PBI_DIST"].clip(lower=1e-9))
    df["rural"] = (df["ZON"] == 1).astype(int)
    df["mujer"] = (df["GEN"] == 1).astype(int)
    df["post_covid"] = (df["Años"] >= 2020).astype(int)
    inicio = np.where(df["GES"] == 1, 2015, 2019)
    df["evt_term"] = df["Años"].astype(int) - inicio      # 0..3 within the term

    # --- Integrity block (Project 2 focal variable) ---
    df["DEN_SEN"] = pd.to_numeric(df["DEN_SEN"], errors="coerce")
    df["con_denuncia"] = (df["DEN_SEN"] > 0).astype(int)          # threshold, >=1
    df["den_multiple"] = (df["DEN_SEN"] >= 2).astype(int)         # intensity, >=2
    df["log1p_den"] = np.log1p(df["DEN_SEN"].clip(lower=0))       # compressed dose
    df["den_sq"] = df["DEN_SEN"].clip(lower=0) ** 2
    df["den_cat"] = pd.cut(
        df["DEN_SEN"].clip(lower=0),
        bins=[-0.5, 0.5, 1.5, np.inf],
        labels=["zero", "one", "two_plus"],
    )

    # Term-level integrity stock and between-term switches (H1/H4 event study).
    # DEN_SEN is constant within every district-term, so the term mean equals the stock.
    term_stock = (
        df.groupby(["dist_id", "GES"], observed=True)["DEN_SEN"].transform("mean")
    )
    df["den_term"] = term_stock
    t1 = df.loc[df["GES"] == 1].groupby("dist_id", observed=True)["DEN_SEN"].mean()
    t2 = df.loc[df["GES"] == 2].groupby("dist_id", observed=True)["DEN_SEN"].mean()
    both = t1.index.intersection(t2.index)
    switch = pd.DataFrame({
        "dist_id": both,
        "den_t1": t1.loc[both].to_numpy(),
        "den_t2": t2.loc[both].to_numpy(),
    })
    switch["delta_den"] = switch["den_t2"] - switch["den_t1"]
    switch["switcher"] = (switch["delta_den"].abs() > 1e-9).astype(int)
    switch["entra_tratado"] = ((switch["den_t1"] <= 1e-9) & (switch["den_t2"] > 1e-9)).astype(int)
    switch["sale_tratado"] = ((switch["den_t1"] > 1e-9) & (switch["den_t2"] <= 1e-9)).astype(int)
    switch["always_tratado"] = ((switch["den_t1"] > 1e-9) & (switch["den_t2"] > 1e-9)).astype(int)
    df = df.merge(switch, on="dist_id", how="left")
    for c in ["delta_den", "switcher", "entra_tratado", "sale_tratado", "always_tratado"]:
        df[c] = df[c].fillna(0)
    df["pbi_tercile"] = pd.qcut(df["log_PBI"], 3, labels=[1, 2, 3], duplicates="drop")

    if "Nivel_Instrucción" in df.columns:
        df["posgrado"] = df["Nivel_Instrucción"].isin(["Maestro", "Doctor"]).astype(int)
        df["doctor"] = (df["Nivel_Instrucción"] == "Doctor").astype(int)

    df["Años"] = df["Años"].astype(int)

    if strict:
        validar_panel(df)
    return df


def validar_panel(df: pd.DataFrame) -> pd.DataFrame:
    """Assert the structural invariants of the panel. Returns a check table."""
    checks = [
        ("n_rows", len(df), N_ROWS_EXPECTED, len(df) == N_ROWS_EXPECTED),
        ("n_districts", df["dist_id"].nunique(), N_DISTRICTS_EXPECTED,
         df["dist_id"].nunique() == N_DISTRICTS_EXPECTED),
        ("n_years", df["Años"].nunique(), 8, df["Años"].nunique() == 8),
        ("duplicated_dist_year", int(df.duplicated(["dist_id", "Años"]).sum()), 0,
         df.duplicated(["dist_id", "Años"]).sum() == 0),
        ("epgp_in_unit_interval", float(df["EPGP"].min()), 0.0,
         bool(df["EPGP"].min() >= -1e-9 and df["EPGP"].max() <= 1 + 1e-9)),
        ("a_exfp_no_negatives", float(df["A_EXFP"].min()), 0.0,
         bool(df["A_EXFP"].min() >= 0)),
    ]
    out = pd.DataFrame(checks, columns=["check", "observed", "expected", "passed"])
    failed = out.loc[~out["passed"], "check"].tolist()
    if failed:
        raise AssertionError(f"Panel validation failed: {failed}\n{out}")
    return out


def set_panel_index(df: pd.DataFrame) -> pd.DataFrame:
    return df.set_index(["dist_id", "Años"])


if __name__ == "__main__":
    d = cargar_panel()
    print(validar_panel(d).to_string(index=False))
    print(f"\nDEN_SEN zero share: {d['DEN_SEN'].eq(0).mean():.4f}")
