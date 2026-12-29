"""Covariables y deltas estrictamente anteriores a las elecciones 2014/2018.

Niveles `pre_*`: promedios MEF 2012–2014 o 2015–2018 y RENAMU en el año de
referencia de la elección. Deltas `delta_*`: y1 - y0, con ventanas 2012→2014
y 2015→2018. El delta de planilla (solo 2018) usa RENAMU 2014→2018 por
`anio_referencia`; no se imputan no-respuestas. Todos los años terminan en la
elección, sin información del mandato posterior.

Salida: data/interim/rdd_pre_treatment_covariates.parquet.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import INTERIM, ROOT  # noqa: E402
from fiscal_variables import add_derived_fiscal_variables, add_real_columns  # noqa: E402

MEF_WINDOWS = {2014: (2012, 2014), 2018: (2015, 2018)}
RENAMU_REF = {2014: 2014, 2018: 2018}
MEF_DELTA_VARIABLES = (
    "exec_rate_capital",
    "log_pim_capital_real",
    "log_devengado_capital_real",
    "pim_rdr_real",
)


def endpoint_delta(wide: pd.DataFrame, variable: str, y0: int, y1: int) -> pd.Series:
    """Diferencia estricta de extremos; NaN si cualquiera de los dos falta."""
    return wide[f"{variable}_{y1}"] - wide[f"{variable}_{y0}"]


def build_pre_covariates() -> pd.DataFrame:
    mef = pd.read_parquet(INTERIM / "mef_fiscal_panel.parquet")
    mef["ubigeo_inei"] = mef["ubigeo_inei"].astype(str).str.zfill(6)
    mef["anio"] = pd.to_numeric(mef["anio"]).astype(int)
    if mef.duplicated(["ubigeo_inei", "anio"]).any():
        raise ValueError("MEF debe ser único por ubigeo_inei y anio")
    mef = add_derived_fiscal_variables(add_real_columns(mef, ROOT / "config" / "ipc_peru_anual.csv"))

    renamu = pd.read_parquet(INTERIM / "renamu_capacity.parquet")
    renamu["ubigeo_inei"] = renamu["UBIGEO"].astype(str).str.zfill(6)
    renamu["anio_referencia"] = pd.to_numeric(renamu["anio_referencia"]).astype(int)
    if renamu.duplicated(["ubigeo_inei", "anio_referencia"]).any():
        raise ValueError("RENAMU debe ser único por ubigeo_inei y anio_referencia")

    frames = []
    for election, (y0, y1) in MEF_WINDOWS.items():
        w = mef.loc[mef["anio"].between(y0, y1)]
        num = w.select_dtypes(include="number").columns.difference(["anio"])
        g = w.groupby("ubigeo_inei")[list(num)].mean().reset_index()
        g["eleccion"] = election
        g["periodo_mef"] = f"{y0}-{y1}"
        g = g.add_prefix("pre_").rename(columns={
            "pre_ubigeo_inei": "ubigeo_inei", "pre_eleccion": "eleccion",
            "pre_periodo_mef": "periodo_mef",
        })

        r = renamu.loc[renamu["anio_referencia"] == RENAMU_REF[election]]
        rcols = [c for c in r.columns if c.startswith("personal_")]
        rg = r.groupby("ubigeo_inei")[rcols].mean().reset_index()
        rg["eleccion"] = election
        rg = rg.add_prefix("pre_").rename(columns={
            "pre_ubigeo_inei": "ubigeo_inei", "pre_eleccion": "eleccion",
        })
        g = g.merge(rg, on=["ubigeo_inei", "eleccion"], how="left", validate="one_to_one")

        endpoints = w.set_index(["ubigeo_inei", "anio"])[list(MEF_DELTA_VARIABLES)].unstack("anio")
        endpoints.columns = [f"{variable}_{year}" for variable, year in endpoints.columns]
        for variable in MEF_DELTA_VARIABLES:
            g[f"delta_{y0}_{y1}_{variable}"] = g["ubigeo_inei"].map(
                endpoint_delta(endpoints, variable, y0, y1))

        if election == 2018:
            payroll = renamu.loc[renamu["anio_referencia"].isin([2014, 2018])].pivot(
                index="ubigeo_inei", columns="anio_referencia",
                values="personal_planilla_homogeneo")
            delta = payroll[2018] - payroll[2014]
            g["delta_2014_2018_personal_planilla_homogeneo"] = g["ubigeo_inei"].map(delta)
        frames.append(g)

    out = pd.concat(frames, ignore_index=True)
    if out.duplicated(["ubigeo_inei", "eleccion"]).any():
        raise AssertionError("Clave duplicada en covariables pre-elección")
    return out


def main() -> int:
    out = build_pre_covariates()
    out.to_parquet(INTERIM / "rdd_pre_treatment_covariates.parquet", index=False)
    out.to_csv(INTERIM / "rdd_pre_treatment_covariates.csv", index=False)
    delta_cols = [c for c in out if c.startswith("delta_")]
    print(f"[FASE 4b] covariables pre-tratamiento: {len(out)} filas ({out.eleccion.value_counts().to_dict()}), {out.shape[1]} columnas")
    for col in delta_cols:
        print(f"[FASE 4b] {col}: {out[col].notna().sum()} deltas válidos")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
