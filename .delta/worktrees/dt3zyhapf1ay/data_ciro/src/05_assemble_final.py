"""Fase 4 — Ensamblaje del panel maestro (Gate 4).

Base: panel de Gate 0 (data/interim/panel_2015_2022_norm.parquet), una fila por
(UBIGEO, Años). Ninguna unión puede multiplicar filas: cada merge usa
validate="one_to_one" / "many_to_one" explícito.

Módulos unidos:
  - Fase 2 (ONPE elecciones): mapeo mandato -> term_year según la elección que
    eligió al alcalde en cada año:
        elección 2010 -> mandato 2011–2014
        elección 2014 -> mandato 2015–2018
        elección 2018 -> mandato 2019–2022
    Se añade term_year ∈ {1,2,3,4} (año del mandato). También se agregan los márgenes
    electorales del distrito correspondientes al año de elección del mandato.
  - Fase 3 (RENAMU capacidad): por (UBIGEO, anio_referencia) -> la variable RENAMU
    del año calendario se une con Años = anio_referencia.
  - Fase 1 (MEF fiscal): por (ubigeo_inei, anio).

Salida: data/processed/master_panel.parquet + reports/master_panel_audit.md
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import INTERIM, PROCESSED, REPORTS, ROOT  # noqa: E402
from fiscal_variables import (  # noqa: E402
    LOG_BASES,
    add_derived_fiscal_variables,
    add_real_columns,
)
from qa_master_panel import FLAG_COLUMNS, add_qa_columns  # noqa: E402

ROOT_CFG = ROOT / "config"

# election -> years of the mandate it elected
ELECTION_TO_MANDATE = {
    2010: [2011, 2012, 2013, 2014],
    2014: [2015, 2016, 2017, 2018],
    2018: [2019, 2020, 2021, 2022],
}

EPGP_CV_COLUMNS = (
    "A_EXFP", "A_EDUF", "EDAD", "DEN_SEN", "GEN", "PROF",
    "Experiencia", "Nivel_Instrucción",
)


def renamu_2022_attrition_audit(master: pd.DataFrame) -> pd.DataFrame:
    """Atrición departamental y comparación no paramétrica con/sin respuesta.

    Las comparaciones son diagnósticos de selección en no-respuesta, no efectos
    causales. Cada variable usa sus pares completos y conserva los NaN RENAMU.
    """
    y22 = master.loc[master["anio"].eq(2022)].copy()
    y22["missing_renamu"] = y22["personal_planilla_homogeneo"].isna()
    dept = (y22.groupby("DEPARTAMENTOS", as_index=False)
            .agg(n_distritos=("ubigeo_inei", "size"), n_missing=("missing_renamu", "sum")))
    dept["missing_pct"] = dept["n_missing"] / dept["n_distritos"] * 100.0
    dept = dept.rename(columns={"DEPARTAMENTOS": "departamento"})
    dept.insert(0, "seccion", "departamento")
    total = pd.DataFrame([{
        "seccion": "total", "departamento": "TOTAL",
        "n_distritos": len(y22), "n_missing": int(y22["missing_renamu"].sum()),
        "missing_pct": y22["missing_renamu"].mean() * 100.0,
    }])

    comparisons = []
    for variable in ("margin_of_victory", "log_pim_capital_real", "exec_rate_capital"):
        values = pd.to_numeric(y22[variable], errors="coerce")
        observed = values[y22["missing_renamu"]].dropna()
        responded = values[~y22["missing_renamu"]].dropna()
        if len(observed) and len(responded):
            test = stats.mannwhitneyu(observed, responded, alternative="two-sided")
            statistic, p_value = float(test.statistic), float(test.pvalue)
            difference = float(observed.mean() - responded.mean())
        else:
            statistic = p_value = difference = np.nan
        comparisons.append({
            "seccion": "comparacion", "variable": variable,
            "n_grupo_missing": len(observed), "n_grupo_con_dato": len(responded),
            "media_grupo_missing": observed.mean(),
            "media_grupo_con_dato": responded.mean(),
            "diferencia_missing_menos_con_dato": difference,
            "estadistico_mann_whitney": statistic, "p_valor": p_value,
        })
    columns = [
        "seccion", "departamento", "variable", "n_distritos", "n_missing", "missing_pct",
        "n_grupo_missing", "n_grupo_con_dato", "media_grupo_missing",
        "media_grupo_con_dato", "diferencia_missing_menos_con_dato",
        "estadistico_mann_whitney", "p_valor",
    ]
    result = pd.concat([dept, total, pd.DataFrame(comparisons)], ignore_index=True).reindex(columns=columns)
    count_columns = ["n_distritos", "n_missing", "n_grupo_missing", "n_grupo_con_dato"]
    result[count_columns] = result[count_columns].astype("Int64")
    return result


def epgp_winner_cv_audit(base: pd.DataFrame, onpe: pd.DataFrame) -> pd.DataFrame:
    """Cobertura CV en elecciones reñidas del universo Gate 0.

    Gate 0 no contiene DNI. Por ello `winner_party_match` reproduce el chequeo
    disponible (partido ganador ONPE vs. partido del `mayor_id` JNE); no afirma
    una vinculación persona-a-persona entre EPGP y JNE.
    """
    onpe = onpe.copy()
    if "anio_eleccion" not in onpe and "eleccion" in onpe:
        onpe = onpe.rename(columns={"eleccion": "anio_eleccion"})
    onpe["ubigeo_inei"] = onpe["ubigeo_inei"].astype(str).str.zfill(6)
    samples = []
    for election, panel_year in ((2014, 2015), (2018, 2019)):
        close = onpe.loc[
            onpe["anio_eleccion"].eq(election) & onpe["margin_of_victory"].abs().le(0.05)
        ].copy()
        if close.duplicated("ubigeo_inei").any():
            raise ValueError(f"ONPE {election} duplica distritos en elecciones reñidas")
        cv = base.loc[base["anio"].eq(panel_year),
                      ["ubigeo_inei", *EPGP_CV_COLUMNS]]
        sample = close.merge(cv, on="ubigeo_inei", how="inner", validate="one_to_one")
        sample["has_mayor_id"] = sample["mayor_id"].notna()
        sample["winner_party_match"] = sample["onpe_jne_match"] & sample["has_mayor_id"]
        samples.append((str(election), len(close), sample))
    pooled = pd.concat([sample for _, _, sample in samples], ignore_index=True)
    samples.append(("pooled", sum(n for _, n, _ in samples), pooled))

    rows = []
    for election, n_close_onpe, sample in samples:
        n = len(sample)
        n_id = int(sample["has_mayor_id"].sum())
        n_match = int(sample["winner_party_match"].sum())
        row = {
            "eleccion": election,
            "n_close_onpe": n_close_onpe,
            "n_close_gate0": n,
            "n_fuera_gate0": n_close_onpe - n,
            "n_with_mayor_id": n_id,
            "pct_with_mayor_id": n_id / n * 100.0 if n else np.nan,
            "n_winner_party_match": n_match,
            "pct_winner_party_match": n_match / n_id * 100.0 if n_id else np.nan,
        }
        for col in EPGP_CV_COLUMNS:
            row[f"n_{col}"] = int(sample[col].notna().sum())
            row[f"pct_{col}"] = sample[col].notna().mean() * 100.0 if n else np.nan
        rows.append(row)
    return pd.DataFrame(rows)


def build_term_map() -> pd.DataFrame:
    rows = []
    for election, years in ELECTION_TO_MANDATE.items():
        for i, y in enumerate(years, start=1):
            rows.append({"anio": y, "eleccion": election, "term_year": i})
    return pd.DataFrame(rows)


def main() -> int:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)

    base = pd.read_parquet(INTERIM / "panel_2015_2022_norm.parquet")
    base = base.rename(columns={"UBIGEO": "ubigeo_inei", "Años": "anio"})
    base["ubigeo_inei"] = base["ubigeo_inei"].astype(str).str.zfill(6)
    base["anio"] = pd.to_numeric(base["anio"]).astype(int)
    assert not base.duplicated(["ubigeo_inei", "anio"]).any()
    n_rows = len(base)
    if n_rows != 13136:
        raise ValueError(f"El panel Gate 0 debe tener 13136 filas; tiene {n_rows}")

    # --- term mapping
    term = build_term_map()
    out = base.merge(term, on="anio", how="left", validate="many_to_one")
    out["term_year"] = out["term_year"].astype("Int64")
    out["eleccion"] = out["eleccion"].astype("Int64")

    # --- ONPE electoral margins by (ubigeo_inei, eleccion) of the mandate
    onpe = pd.read_parquet(INTERIM / "onpe_district_margins.parquet")
    onpe = onpe.drop_duplicates(["ubigeo_inei", "anio_eleccion"])
    onpe = onpe.rename(columns={"anio_eleccion": "eleccion"})
    keep = ["ubigeo_inei", "eleccion", "margin_of_victory", "votos_1ro", "votos_2do",
            "partido_1ro", "partido_2do", "mayor_id", "mayor_partido", "onpe_jne_match",
            "onpe_jne_status"]
    onpe_k = onpe[keep].copy()
    onpe_k["ubigeo_inei"] = onpe_k["ubigeo_inei"].astype(str).str.zfill(6)
    onpe_k["eleccion"] = pd.to_numeric(onpe_k["eleccion"]).astype(int)
    out = out.merge(onpe_k, on=["ubigeo_inei", "eleccion"], how="left", validate="many_to_one")

    # --- RENAMU capacity: match by anio_referencia
    renamu = pd.read_parquet(INTERIM / "renamu_capacity.parquet")
    renamu = renamu.drop(columns=["anio", "anio_encuesta"])
    renamu = renamu.rename(columns={"UBIGEO": "ubigeo_inei", "anio_referencia": "anio"})
    renamu["ubigeo_inei"] = renamu["ubigeo_inei"].astype(str).str.zfill(6)
    renamu["anio"] = pd.to_numeric(renamu["anio"]).astype(int)
    out = out.merge(renamu, on=["ubigeo_inei", "anio"], how="left", validate="many_to_one")

    # --- MEF fiscal panel by (ubigeo_inei, anio)
    mef = pd.read_parquet(INTERIM / "mef_fiscal_panel.parquet")
    mef["ubigeo_inei"] = mef["ubigeo_inei"].astype(str).str.zfill(6)
    mef["anio"] = pd.to_numeric(mef["anio"]).astype(int)
    # IPC deflator (2021 = 100) -> _real in constant 2021 soles.
    # RO y RDR incluyen ambos lados (PIM y devengado).
    mef = add_real_columns(mef, ROOT_CFG / "ipc_peru_anual.csv")
    out = out.merge(mef, on=["ubigeo_inei", "anio"], how="left", validate="many_to_one")
    out = add_derived_fiscal_variables(out)

    assert len(out) == n_rows == 13136
    assert out.duplicated(["ubigeo_inei", "anio"]).sum() == 0
    original_columns = out.columns.copy()
    original = out.copy(deep=True)
    out = add_qa_columns(out)
    pd.testing.assert_frame_equal(out[original_columns], original)
    out["ubigeo_inei"] = out["ubigeo_inei"].astype(str).str.zfill(6)
    assert out["ubigeo_inei"].str.fullmatch(r"\d{6}").all()
    out.to_parquet(PROCESSED / "master_panel.parquet", index=False)
    out.to_csv(PROCESSED / "master_panel.csv", index=False)
    print("[FASE 4 QA] " + "; ".join(f"{col}={int(out[col].sum())}" for col in FLAG_COLUMNS))

    # --- pre-election deltas (also regenerated here so real RO/RDR stay in sync)
    pre_module = importlib.import_module("05b_rdd_pre_covariates")
    pre = pre_module.build_pre_covariates()
    pre.to_parquet(INTERIM / "rdd_pre_treatment_covariates.parquet", index=False)
    pre.to_csv(INTERIM / "rdd_pre_treatment_covariates.csv", index=False)

    # --- data-quality audits
    attrition = renamu_2022_attrition_audit(out)
    attrition.to_csv(REPORTS / "renamu_2022_attrition.csv", index=False)
    epgp_audit = epgp_winner_cv_audit(base, onpe)
    epgp_audit.to_csv(REPORTS / "epgp_winner_cv_audit.csv", index=False)

    # --- audit report
    modules = {
        "EPGP": "EPGP",
        "RENAMU (personal_total)": "personal_total",
        "RENAMU (personal_directivos)": "personal_directivos",
        "RENAMU (personal_profesional)": "personal_profesional",
        "RENAMU (personal_tecnico)": "personal_tecnico",
        "MEF (pim_total_nom)": "pim_total_nom",
        "MEF (devengado_total_nom)": "devengado_total_nom",
        "MEF (exec_rate_capital)": "exec_rate_capital",
        "MEF (pim_ro_real)": "pim_ro_real",
        "MEF (devengado_ro_real)": "devengado_ro_real",
        "MEF (pim_rdr_real)": "pim_rdr_real",
        "MEF (devengado_rdr_real)": "devengado_rdr_real",
        "MEF (pim_to_pia_capital)": "pim_to_pia_capital",
        "MEF (exec_rate_total)": "exec_rate_total",
        "ONPE (margin_of_victory)": "margin_of_victory",
        "JNE (mayor_id)": "mayor_id",
    }
    lines = ["# Auditoría del panel maestro (Gate 4)", ""]
    lines.append(f"Filas: **{len(out)}** (panel base: {n_rows}); columnas: {out.shape[1]}")
    lines.append("Duplicados (ubigeo_inei, anio): **0**")
    lines.append("")
    lines.append("## Cobertura (% non-null) por módulo y año")
    lines.append("")
    lines.append("| módulo | " + " | ".join(str(y) for y in sorted(out.anio.unique())) + " |")
    lines.append("|---|" + "|".join(["---"] * out.anio.nunique()) + "|")
    for label, col in modules.items():
        vals = []
        for y in sorted(out.anio.unique()):
            sub = out.loc[out.anio == y, col]
            vals.append(f"{sub.notna().mean() * 100:.0f}%" if col in out else "n/a")
        lines.append(f"| {label} | " + " | ".join(vals) + " |")
    lines.append("")
    # term mapping check
    chk = out.groupby("anio")["eleccion"].first().to_dict()
    lines.append("## Mapeo elección → año/mandato")
    lines.append("")
    for y in sorted(chk):
        lines.append(f"- {y}: elección {int(chk[y])} (term_year {int(out.loc[out.anio == y, 'term_year'].iloc[0])})")
    exp_2015_2018 = all(int(chk[y]) == 2014 for y in (2015, 2016, 2017, 2018))
    exp_2019_2022 = all(int(chk[y]) == 2018 for y in (2019, 2020, 2021, 2022))
    lines.append("")
    lines.append(f"- 2015–2018 apunta a elección 2014: **{exp_2015_2018}**")
    lines.append(f"- 2019–2022 apunta a elección 2018: **{exp_2019_2022}**")
    lines.append("")
    lines.append("## Variables fiscales reales, razones y logs")
    lines.append("")
    lines.append("- Reales: nominal / IPC * 100, IPC anual base 2021=100 (`config/ipc_peru_anual.csv`).")
    lines.append("- `pim_to_pia_capital`: NaN si PIA real <= 0 o falta; `exec_rate_total`: NaN si PIM total real <= 0 o falta.")
    lines.append("- Los tres logs son `ln(x)` para x > 0, no `log1p`; x <= 0 o ausente queda NaN.")
    lines.append("- Porcentaje de ceros de la variable original sobre las 13.136 filas (no se convierten en log=0):")
    lines.append("")
    lines.append("| variable_original | n_cero | pct_ceros | n_no_positivo_o_nan | n_log_valido |")
    lines.append("|---|---:|---:|---:|---:|")
    for base_col in LOG_BASES:
        values = out[base_col]
        n_zero = int(values.eq(0).sum())
        pct_zero = n_zero / len(out) * 100.0
        n_not_positive = int((values.isna() | values.le(0)).sum())
        n_log = int(out[f"log_{base_col}"].notna().sum())
        lines.append(f"| {base_col} | {n_zero} | {pct_zero:.6f} | {n_not_positive} | {n_log} |")

    lines.append("")
    lines.append("## Cobertura de deltas pre-elección")
    lines.append("")
    lines.append("Los deltas son diferencias de extremos y exigen ambos valores observados; no hay imputación RENAMU.")
    lines.append("")
    lines.append("| eleccion | delta | n_valido | pct_valido |")
    lines.append("|---:|---|---:|---:|")
    for election, (y0, y1) in pre_module.MEF_WINDOWS.items():
        group = pre.loc[pre["eleccion"].eq(election)]
        delta_cols = [c for c in pre if c.startswith(f"delta_{y0}_{y1}_")]
        if election == 2018:
            delta_cols.append("delta_2014_2018_personal_planilla_homogeneo")
        for col in delta_cols:
            lines.append(f"| {election} | {col} | {group[col].notna().sum()} | {group[col].notna().mean() * 100:.3f} |")

    lines.append("")
    lines.append("## Atrición RENAMU 2022 y ganadores EPGP")
    lines.append("")
    missing_2022 = int(attrition.loc[attrition["seccion"].eq("total"), "n_missing"].iloc[0])
    lines.append(f"- RENAMU 2022 (`anio_referencia`, encuesta 2023): **{missing_2022}** distritos sin `personal_planilla_homogeneo`; se conserva como no-respuesta genuina.")
    lines.append("- `renamu_2022_attrition.csv`: porcentajes por departamento y Mann–Whitney bilateral con n y diferencia de medias; diagnóstico, no prueba de aleatoriedad.")
    for _, row in attrition.loc[attrition["seccion"].eq("comparacion")].iterrows():
        lines.append(f"- Atrición, {row['variable']}: n_missing={int(row['n_grupo_missing'])}, n_con_dato={int(row['n_grupo_con_dato'])}, diferencia={row['diferencia_missing_menos_con_dato']:.9g}, p={row['p_valor']:.9g}.")
    for _, row in epgp_audit.iterrows():
        lines.append(f"- EPGP {row['eleccion']}: {row['n_close_gate0']} distritos Gate 0; mayor_id={row['n_with_mayor_id']} ({row['pct_with_mayor_id']:.3f}%); partido coincidente={row['n_winner_party_match']} ({row['pct_winner_party_match']:.3f}% entre quienes tienen mayor_id).")
    lines.append("- Gate 0 no tiene DNI: la coincidencia EPGP–JNE reportada es de partido del ganador, no identidad persona-a-persona. En 2018 hay 9 distritos reñidos ONPE fuera de Gate 0; la cobertura CV usa 361+361.")
    lines.append("")
    lines.append("## Notas")
    lines.append("- RENAMU se une por `anio_referencia` (encuesta del año publica al 31-dic del año anterior);")
    lines.append("  el cruce con MEF y con el mandato usa el año calendario de la fila.")
    lines.append("- Ningún merge multiplicó filas (validate='many_to_one' en los tres).")
    (REPORTS / "master_panel_audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[FASE 4] master_panel: {len(out)} filas, {out.shape[1]} columnas; 2015-18->2014: {exp_2015_2018}, 2019-22->2018: {exp_2019_2022}")
    print(f"[FASE 4b] RENAMU 2022 missing: {missing_2022}; pre-covariates: {len(pre)} filas")
    print(attrition.loc[attrition["seccion"].eq("comparacion"),
                        ["variable", "n_grupo_missing", "n_grupo_con_dato",
                         "diferencia_missing_menos_con_dato", "p_valor"]].to_string(index=False))
    print(epgp_audit[["eleccion", "n_close_gate0", "n_with_mayor_id",
                      "n_winner_party_match", "pct_winner_party_match"]].to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
