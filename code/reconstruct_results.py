#!/usr/bin/env python3
"""Reconstruct the analyses that can be recovered from the Ciro manuscript and workbook.

This is a new, documented reconstruction, not the original authors' missing analysis code.
It deliberately reports unsupported/underspecified results as such rather than inventing
inputs, specifications, or results.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from io_panel import cargar_panel
from linearmodels.panel import PanelOLS, RandomEffects
from scipy import stats
from sklearn.linear_model import LassoCV
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "data" / "TESIS_PhD2 - DICOTOMICA.xlsx"
DEFAULT_OUTPUT = ROOT / "results"
EXPECTED_SOURCE_SHA256 = "3dd7fd565e565a3a8fdf799a971673eb8c5ce1b194f4cbb81f3719e158772c8b"
SEED = 20261021
TREATMENTS = ["A_EXFP", "A_EDUF"]
PAPER_NOTE_CONTROLS = ["EDAD", "con_denuncia", "log_PBI", "IDH_DIST"]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require_columns(frame: pd.DataFrame, columns: list[str]) -> None:
    absent = [column for column in columns if column not in frame.columns]
    if absent:
        raise ValueError(f"Faltan columnas requeridas: {absent}")


def make_controls(frame: pd.DataFrame, *, no_gdp_hdi: bool = False,
                  expanded: bool = False) -> pd.DataFrame:
    """Build only covariates present in the received workbook.

    PIM-per-capita and transfer-intensity controls described in the PDF are not present
    in its documented workbook schema and are therefore not fabricated here.
    """
    columns = ["EDAD", "con_denuncia"]
    if not no_gdp_hdi:
        columns += ["log_PBI", "IDH_DIST"]
    if expanded:
        columns += ["mujer", "rural", "UNIV", "INST"]
    require_columns(frame, columns)
    numeric: pd.DataFrame = pd.DataFrame(
        frame.loc[:, columns].astype(float).copy(), index=frame.index, columns=pd.Index(columns)
    )
    if expanded:
        categorical = [name for name in ("REG", "PROF") if name in frame.columns]
        if categorical:
            dummies = pd.get_dummies(
                frame[categorical].astype("string"),
                prefix=categorical,
                drop_first=True,
                dtype=float,
            )
            numeric = pd.concat([numeric, dummies], axis=1)
    return numeric


def make_exog(frame: pd.DataFrame, *, no_gdp_hdi: bool = False,
              expanded: bool = False, intercept: bool = False) -> pd.DataFrame:
    require_columns(frame, TREATMENTS)
    exog = pd.concat(
        [frame[TREATMENTS].astype(float),
         make_controls(frame, no_gdp_hdi=no_gdp_hdi, expanded=expanded)],
        axis=1,
    )
    if intercept:
        exog.insert(0, "const", 1.0)
    return exog


def panel_fit(frame: pd.DataFrame, *, model_name: str, entity_effects: bool,
              time_effects: bool, no_gdp_hdi: bool = False,
              expanded: bool = False) -> tuple[list[dict], object]:
    panel = frame.set_index(["dist_id", "Años"]).sort_index()
    exog = make_exog(panel, no_gdp_hdi=no_gdp_hdi, expanded=expanded,
                     intercept=not (entity_effects or time_effects))
    model = PanelOLS(
        panel["EPGP"].astype(float), exog,
        entity_effects=entity_effects,
        time_effects=time_effects,
        drop_absorbed=True,
        check_rank=False,
    )
    fitted = model.fit(
        cov_type="clustered", cluster_entity=True,
        debiased=True, group_debias=True,
    )
    rows = []
    for variable in TREATMENTS:
        if variable not in fitted.params.index:
            continue
        interval = fitted.conf_int().loc[variable]
        rows.append({
            "model": model_name,
            "variable": variable,
            "estimate": float(fitted.params[variable]),
            "se_cluster": float(fitted.std_errors[variable]),
            "t_stat": float(fitted.tstats[variable]),
            "p_value": float(fitted.pvalues[variable]),
            "ci95_low": float(interval.iloc[0]),
            "ci95_high": float(interval.iloc[1]),
            "n": int(fitted.nobs),
            "clusters": int(panel.index.get_level_values("dist_id").nunique()),
            "interpretation": "asociacion; no identifica por si sola un efecto causal",
        })
    return rows, fitted


def clustered_ols(y: np.ndarray, x: np.ndarray, clusters: np.ndarray) -> dict:
    """OLS with CR1 cluster covariance; one-row-per-district cases reduce to HC1."""
    y = np.asarray(y, dtype=float).reshape(-1)
    x = np.asarray(x, dtype=float)
    cluster_codes, cluster_values = pd.factorize(pd.Series(clusters), sort=True)
    n, k = x.shape
    if n <= k:
        raise ValueError(f"OLS sin grados de libertad: n={n}, k={k}")
    groups = len(cluster_values)
    if groups < 2:
        raise ValueError("Se requieren al menos dos conglomerados")
    bread = np.linalg.pinv(x.T @ x)
    beta = bread @ (x.T @ y)
    residual = y - x @ beta
    scores = x * residual[:, None]
    cluster_scores = np.zeros((groups, k), dtype=float)
    np.add.at(cluster_scores, cluster_codes, scores)
    meat = cluster_scores.T @ cluster_scores
    correction = (groups / (groups - 1)) * ((n - 1) / (n - k))
    covariance = bread @ meat @ bread * correction
    se = np.sqrt(np.clip(np.diag(covariance), 0, None))
    t_stat = np.divide(beta, se, out=np.full_like(beta, np.nan), where=se > 0)
    dof = groups - 1
    p_value = 2 * stats.t.sf(np.abs(t_stat), dof)
    critical = stats.t.ppf(0.975, dof)
    return {
        "beta": beta, "se": se, "t": t_stat, "p": p_value,
        "lower": beta - critical * se, "upper": beta + critical * se,
        "n": n, "clusters": groups, "dof": dof, "residual": residual,
    }


def append_ols_rows(rows: list[dict], label: str, outcome: str,
                    names: list[str], fit: dict, n: int | None = None) -> None:
    for index, variable in enumerate(names):
        if variable == "const":
            continue
        rows.append({
            "model": label, "outcome": outcome, "variable": variable,
            "estimate": float(fit["beta"][index]),
            "se_cluster": float(fit["se"][index]),
            "t_stat": float(fit["t"][index]),
            "p_value": float(fit["p"][index]),
            "ci95_low": float(fit["lower"][index]),
            "ci95_high": float(fit["upper"][index]),
            "n": int(n if n is not None else fit["n"]),
            "clusters": int(fit["clusters"]),
        })


def first_difference_estimates(frame: pd.DataFrame) -> list[dict]:
    columns = TREATMENTS + PAPER_NOTE_CONTROLS + ["mujer", "rural"]
    available = [column for column in columns if column in frame.columns]
    differenced = frame.sort_values(["dist_id", "Años"]).copy()
    differenced["previous_year"] = differenced.groupby("dist_id", sort=False)["Años"].shift()
    differenced["d_EPGP"] = differenced.groupby("dist_id", sort=False)["EPGP"].diff()
    for column in available:
        differenced[f"d_{column}"] = differenced.groupby("dist_id", sort=False)[column].diff()
    regressors = [f"d_{name}" for name in available]
    required = ["d_EPGP"] + regressors
    sample = differenced.loc[
        differenced["Años"].sub(differenced["previous_year"]).eq(1)
    ].dropna(subset=required).copy()
    varying = [name for name in regressors if sample[name].nunique(dropna=True) > 1]
    x_frame = sample[varying].astype(float).copy()
    x_frame.insert(0, "const", 1.0)
    fit = clustered_ols(
        sample["d_EPGP"].to_numpy(), x_frame.to_numpy(), sample["dist_id"].to_numpy()
    )
    rows = []
    append_ols_rows(rows, "first_differences_reconstruction", "d_EPGP",
                    [name.removeprefix("d_") for name in x_frame.columns], fit)
    return rows


def two_way_residuals(frame: pd.DataFrame, columns: list[str],
                      max_iter: int = 1000, tolerance: float = 1e-10) -> pd.DataFrame:
    """Alternating projections onto district and year FE, including unbalanced samples."""
    values: pd.DataFrame = pd.DataFrame(
        frame.loc[:, columns].astype(float).copy(), index=frame.index, columns=pd.Index(columns)
    )
    for _ in range(max_iter):
        previous = values.to_numpy(copy=True)
        values -= values.groupby(frame["dist_id"], sort=False).transform("mean")
        values -= values.groupby(frame["Años"], sort=False).transform("mean")
        if np.max(np.abs(values.to_numpy() - previous)) < tolerance:
            break
    else:
        raise RuntimeError("La residualizacion de dos vias no convergio")
    return values


def dml_lasso(frame: pd.DataFrame, *, folds: int = 5) -> list[dict]:
    """Cross-fit Lasso nuisance functions after two-way FE residualisation.

    Fold count, tuning details and fold assignment are reconstructed choices because the
    manuscript does not publish the original fitted objects or full code.
    """
    control = make_controls(frame, expanded=True)
    raw_x = control.to_numpy(dtype=float)
    raw_t = frame[TREATMENTS].to_numpy(dtype=float)
    raw_y = frame[["EPGP"]].to_numpy(dtype=float)
    combined = np.column_stack([raw_y, raw_t, raw_x])
    names = ["EPGP"] + TREATMENTS + list(control.columns)
    unresidualized = pd.DataFrame(combined, columns=pd.Index(names), index=frame.index)
    residualized = two_way_residuals(
        pd.concat([frame[["dist_id", "Años"]], unresidualized], axis=1), names
    )
    y_resid = residualized["EPGP"].to_numpy()
    t_resid = residualized[TREATMENTS].to_numpy()
    x_resid = residualized[list(control.columns)].to_numpy()
    keep = np.nanstd(x_resid, axis=0) > 1e-10
    x_resid = x_resid[:, keep]
    if x_resid.shape[1] == 0:
        raise ValueError("Sin covariables variables para DML")

    group_values = frame["dist_id"].to_numpy()
    splitter = GroupKFold(n_splits=min(folds, pd.Series(group_values).nunique()))
    y_hat = np.full(len(frame), np.nan)
    t_hat = np.full_like(t_resid, np.nan)
    for train, test in splitter.split(x_resid, y_resid, groups=group_values):
        for target, destination in [(y_resid, y_hat)]:
            learner = make_pipeline(
                StandardScaler(),
                LassoCV(cv=5, max_iter=20000, n_alphas=100),
            )
            learner.fit(x_resid[train], target[train])
            destination[test] = learner.predict(x_resid[test])
        for index in range(t_resid.shape[1]):
            learner = make_pipeline(
                StandardScaler(),
                LassoCV(cv=5, max_iter=20000, n_alphas=100),
            )
            learner.fit(x_resid[train], t_resid[train, index])
            t_hat[test, index] = learner.predict(x_resid[test])

    valid = np.isfinite(y_hat) & np.isfinite(t_hat).all(axis=1)
    y_orthogonal = y_resid[valid] - y_hat[valid]
    t_orthogonal = t_resid[valid] - t_hat[valid]
    fit = clustered_ols(y_orthogonal, t_orthogonal, group_values[valid])
    rows = []
    append_ols_rows(rows, "panel_DML_LassoCV_5fold_reconstructed", "EPGP_residual",
                    TREATMENTS, fit)
    for row in rows:
        row["specification_note"] = (
            "Dos vias por proyecciones alternas; 5 folds externos por distrito; "
            "LassoCV interno por filas. No se conoce el ajuste exacto del manuscrito."
        )
    return rows


def ols_with_region_fe(frame: pd.DataFrame, outcome: str,
                       regressors: list[str], label: str) -> list[dict]:
    keep = [outcome, "REG", "dist_id"] + regressors
    sample = frame.dropna(subset=keep).copy()
    region = pd.get_dummies(
        sample["REG"].astype("string"), prefix="REG", drop_first=True, dtype=float
    )
    x = pd.concat([sample[regressors].astype(float), region], axis=1)
    x.insert(0, "const", 1.0)
    fit = clustered_ols(sample[outcome].to_numpy(), x.to_numpy(),
                        sample["dist_id"].to_numpy())
    rows: list[dict] = []
    append_ols_rows(rows, label, outcome, list(x.columns), fit)
    return rows


def negative_controls(frame: pd.DataFrame) -> list[dict]:
    first = frame.loc[frame["Años"].between(2015, 2018)].groupby("dist_id").agg(
        S1=("A_EXFP", "mean"), E1=("A_EDUF", "mean"), Y1=("EPGP", "mean")
    )
    second = frame.loc[frame["Años"].between(2019, 2022)].groupby("dist_id").agg(
        S2=("A_EXFP", "mean"), E2=("A_EDUF", "mean"), Y2=("EPGP", "mean")
    )
    base = frame.loc[frame["Años"].eq(2015),
                     ["dist_id", "log_PBI", "IDH_DIST", "REG"]].drop_duplicates("dist_id")
    district = first.join(second, how="inner").join(base.set_index("dist_id"), how="inner")
    district = district.rename(columns={"log_PBI": "GDP2015", "IDH_DIST": "HDI2015"})
    district["dS"] = district["S2"] - district["S1"]
    district["dE"] = district["E2"] - district["E1"]
    district["dY"] = district["Y2"] - district["Y1"]
    mean_experience = frame.groupby("dist_id")["A_EXFP"].mean()
    mean_experience.name = "Sbar"
    mean_education = frame.groupby("dist_id")["A_EDUF"].mean()
    mean_education.name = "Ebar"
    district = district.join(mean_experience, how="left").join(mean_education, how="left")
    district = district.reset_index()

    rows: list[dict] = []
    for outcome in ("GDP2015", "HDI2015"):
        rows += ols_with_region_fe(
            district, outcome, ["Sbar", "Ebar"], f"between_{outcome}"
        )
        rows += ols_with_region_fe(
            district, outcome, ["dS", "dE"], f"first_difference_{outcome}"
        )
        changers = district.loc[district["dS"].abs() > 1e-12]
        rows += ols_with_region_fe(
            changers, outcome, ["dS", "dE"], f"experience_changers_{outcome}"
        )
        rows += ols_with_region_fe(
            district, outcome, ["S1", "S2", "E1", "E2"], f"term_levels_{outcome}"
        )
    rows += ols_with_region_fe(district, "dY", ["dS", "dE"], "execution_change")

    between = [row for row in rows
               if row["model"] == "between_GDP2015" and row["variable"] == "Sbar"]
    if between:
        row = between[0]
        row["standardized_estimate"] = float(
            row["estimate"] * district["Sbar"].std(ddof=1) / district["GDP2015"].std(ddof=1)
        )
    return rows


def sample_flow(frame: pd.DataFrame, analysis: pd.DataFrame,
                expanded_analysis: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame([
        {"stage": "panel_recibido", "rows": len(frame),
         "districts": frame["dist_id"].nunique(), "years": frame["Años"].nunique(),
         "rows_excluded_vs_panel": 0},
        {"stage": "complete_case_core_analysis", "rows": len(analysis),
         "districts": analysis["dist_id"].nunique(), "years": analysis["Años"].nunique(),
         "rows_excluded_vs_panel": len(frame) - len(analysis)},
        {"stage": "complete_case_expanded_covariates", "rows": len(expanded_analysis),
         "districts": expanded_analysis["dist_id"].nunique(),
         "years": expanded_analysis["Años"].nunique(),
         "rows_excluded_vs_panel": len(frame) - len(expanded_analysis)},
    ])


def descriptives(frame: pd.DataFrame) -> pd.DataFrame:
    variables = [name for name in [
        "EPGP", "A_EXFP", "A_EXFP_original", "A_EDUF", "EDAD", "DEN_SEN",
        "IDH_DIST", "log_PBI", "UNIV", "INST", "EPGP_DICO",
    ] if name in frame.columns]
    rows = []
    for name in variables:
        values = np.asarray(pd.to_numeric(frame[name], errors="coerce"), dtype=float)
        valid = values[np.isfinite(values)]
        rows.append({
            "variable": name, "n_nonmissing": len(valid),
            "n_missing": len(values) - len(valid),
            "mean": float(np.mean(valid)) if len(valid) else np.nan,
            "sd": float(np.std(valid, ddof=1)) if len(valid) > 1 else np.nan,
            "median": float(np.median(valid)) if len(valid) else np.nan,
            "min": float(np.min(valid)) if len(valid) else np.nan,
            "max": float(np.max(valid)) if len(valid) else np.nan,
        })
    return pd.DataFrame(rows)


def sensitivity_rows(estimates: pd.DataFrame) -> pd.DataFrame:
    rows = []
    selected = estimates.loc[estimates["model"].eq("TWFE_table_note")]
    for _, row in selected.iterrows():
        t_value = float(row["t_stat"])
        dof = max(int(row["clusters"]) - 1, 1)
        f_value = t_value / np.sqrt(dof)
        f_abs = abs(f_value)
        rv = 0.5 * (np.sqrt(f_abs ** 4 + 4 * f_abs ** 2) - f_abs ** 2)
        rows.append({
            "variable": row["variable"],
            "cinelli_hazlett_rv_to_zero": float(rv),
            "partial_r2_treatment": float(f_value ** 2 / (1 + f_value ** 2)),
            "note": "Aproximacion a partir del t de TWFE; contrastar con la especificacion exacta del PDF.",
        })
    return pd.DataFrame(rows)


def coverage_table() -> pd.DataFrame:
    rows = [
        ("Panel balanceado, estructura y descriptivos", "RECONSTRUIDO", "Libro Excel, hoja DATA y validaciones heredadas."),
        ("FE, TWFE, TWFE sin GDP/HDI, year-FE y RE", "RECONSTRUCCION", "Se implementan con covariables disponibles; no se recuperaron los objetos del ajuste original."),
        ("Primeras diferencias de ejecucion y capital humano", "RECONSTRUCCION", "Diferencias calendario por distrito; la especificacion original completa no esta preservada."),
        ("DML LassoCV con folds por distrito", "APROXIMADO", "El PDF no fija todos los hiperparametros, folds ni objetos estimados."),
        ("Controles negativos 2015 GDP/HDI: entre y primer paso", "RECONSTRUCCION", "Usa valores del panel en 2015 y medias por termino; unidades/fuentes externas no estan verificadas."),
        ("Manski-Pepper bounds y bootstrap asociado", "NO_RECONSTRUIDO", "Falta la definicion operacional completa del estimando y el codigo de remuestreo que produjo los intervalos."),
        ("Oster delta y calibracion de proporcionalidad", "NO_RECONSTRUIDO", "La version de residualizacion y los valores de R2 usados no estan archivados con este manuscrito."),
        ("COVID-19 DDD y pruebas de tendencias/event study", "NO_RECONSTRUIDO", "No hay especificacion completa ni todas las reglas de contraste/correccion en el expediente de data_ciro."),
        ("Causal forest/CATE y heterogeneidad", "NO_RECONSTRUIDO", "No se preservaron algoritmo, libreria, tuning, folds ni objetos."),
        ("IV, Hansen y Conley plausibly-exogenous", "NO_RECONSTRUIDO", "Instrumentos y especificaciones de exclusion no se pueden determinar exactamente desde el PDF."),
        ("PIM per capita y categorias de intensidad de transferencias", "NO DISPONIBLE", "No aparecen en el esquema del libro fuente archivado; el PDF dice que el PIM en soles no esta en el archivo analitico."),
        ("Interpretacion causal/validez de medicion", "NO CERTIFICADA", "La documentacion del expediente mantiene bloqueada la puerta de procedencia para EPGP y DEN_SEN."),
    ]
    return pd.DataFrame(rows, columns=pd.Index(["claim_or_stage", "status", "limitation"]))


def benchmark_table(estimates: pd.DataFrame, controls: pd.DataFrame) -> pd.DataFrame:
    targets = [
        ("TWFE", "A_EXFP", 0.00340, "Tabla IV del PDF"),
        ("TWFE", "A_EDUF", 0.00182, "Tabla IV del PDF"),
        ("panel_DML_LassoCV_5fold_reconstructed", "A_EXFP", 0.0033, "ATE del abstract y texto del PDF"),
        ("first_differences_reconstruction", "A_EXFP", 0.00805, "Tabla IV del PDF"),
        ("first_differences_reconstruction", "A_EDUF", 0.00194, "Tabla IV del PDF"),
        ("between_GDP2015", "Sbar", 0.0787, "Tabla V del PDF"),
        ("first_difference_GDP2015", "dS", -0.0077, "Tabla V del PDF"),
        ("experience_changers_GDP2015", "dS", 0.0087, "Tabla V del PDF"),
        ("execution_change", "dS", 0.0033, "Tabla V del PDF"),
    ]
    combined = pd.concat([estimates, controls], ignore_index=True, sort=False)
    rows = []
    for model, variable, published, location in targets:
        found = combined.loc[combined["model"].eq(model) & combined["variable"].eq(variable)]
        actual = float(found.iloc[0]["estimate"]) if not found.empty else np.nan
        rows.append({
            "model": model, "variable": variable,
            "published_value": published, "reconstructed_value": actual,
            "difference": actual - published if np.isfinite(actual) else np.nan,
            "source_location": location,
            "interpretation": "Comparacion informativa, no criterio de validacion automatica.",
        })
    return pd.DataFrame(rows)


def run(input_path: Path, output_dir: Path, *, verify_hash: bool) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    if not input_path.is_file():
        raise FileNotFoundError(input_path)
    source_hash = sha256(input_path)
    if verify_hash and source_hash != EXPECTED_SOURCE_SHA256:
        raise ValueError(
            "El SHA-256 del Excel no coincide con el original archivado; "
            "se detiene para no atribuir otro dataset al manuscrito."
        )

    panel = cargar_panel(input_path, strict=True).sort_values(["dist_id", "Años"]).reset_index(drop=True)
    core_required = ["EPGP", "A_EXFP", "A_EDUF", "EDAD", "con_denuncia",
                     "mujer", "rural", "log_PBI", "IDH_DIST", "dist_id", "Años"]
    require_columns(panel, core_required)
    analysis = panel.dropna(subset=core_required).copy()
    expanded_required = core_required + ["REG", "PROF", "UNIV", "INST"]
    require_columns(panel, expanded_required)
    expanded_analysis = panel.dropna(subset=expanded_required).copy()

    panel.to_csv(output_dir / "analysis_panel.csv", index=False)
    analysis.to_csv(output_dir / "analysis_sample_core.csv", index=False)
    expanded_analysis.to_csv(output_dir / "analysis_sample_expanded.csv", index=False)
    sample_flow(panel, analysis, expanded_analysis).to_csv(output_dir / "sample_flow.csv", index=False)
    descriptives(panel).to_csv(output_dir / "descriptive_statistics.csv", index=False)

    estimate_rows: list[dict] = []
    fit_specs = [
        ("pooled_OLS", False, False, False, False),
        ("entity_FE", True, False, False, False),
        ("TWFE_table_note", True, True, False, False),
        ("TWFE_no_GDP_HDI", True, True, True, False),
        ("year_FE_only", False, True, False, False),
        ("TWFE_expanded_available_covariates", True, True, False, True),
    ]
    for label, entity, year, no_gdp_hdi, expanded in fit_specs:
        model_sample = expanded_analysis if expanded else analysis
        result_rows, _ = panel_fit(
            model_sample, model_name=label, entity_effects=entity, time_effects=year,
            no_gdp_hdi=no_gdp_hdi, expanded=expanded,
        )
        estimate_rows.extend(result_rows)

    panel_indexed = analysis.set_index(["dist_id", "Años"]).sort_index()
    re_exog = make_exog(panel_indexed, intercept=True)
    re_fit = RandomEffects(panel_indexed["EPGP"].astype(float), re_exog).fit(
        cov_type="clustered", cluster_entity=True, debiased=True, group_debias=True
    )
    for variable in TREATMENTS:
        if variable not in re_fit.params.index:
            continue
        interval = re_fit.conf_int().loc[variable]
        estimate_rows.append({
            "model": "random_effects", "variable": variable,
            "estimate": float(re_fit.params[variable]),
            "se_cluster": float(re_fit.std_errors[variable]),
            "t_stat": float(re_fit.tstats[variable]),
            "p_value": float(re_fit.pvalues[variable]),
            "ci95_low": float(interval.iloc[0]), "ci95_high": float(interval.iloc[1]),
            "n": int(re_fit.nobs),
            "clusters": int(analysis["dist_id"].nunique()),
            "interpretation": "asociacion; no identifica por si sola un efecto causal",
        })

    estimate_rows.extend(first_difference_estimates(analysis))
    estimate_rows.extend(dml_lasso(expanded_analysis))
    estimates = pd.DataFrame(estimate_rows)
    estimates.to_csv(output_dir / "main_estimates.csv", index=False)

    control_rows = negative_controls(panel)
    control_estimates = pd.DataFrame(control_rows)
    control_estimates.to_csv(output_dir / "negative_control_estimates.csv", index=False)
    sensitivity_rows(estimates).to_csv(output_dir / "sensitivity_available.csv", index=False)
    coverage_table().to_csv(output_dir / "reconstruction_coverage.csv", index=False)
    benchmark_table(estimates, control_estimates).to_csv(
        output_dir / "published_benchmark_comparison.csv", index=False
    )

    manifest = {
        "pipeline_status": "reconstructed_partial_not_original_pipeline",
        "source_file": str(input_path.name),
        "source_sha256": source_hash,
        "source_hash_verified_against_archived_workbook": source_hash == EXPECTED_SOURCE_SHA256,
        "panel_rows": len(panel),
        "districts": int(panel["dist_id"].nunique()),
        "years": sorted(int(year) for year in panel["Años"].unique()),
        "complete_case_core_rows": len(analysis),
        "complete_case_expanded_rows": len(expanded_analysis),
        "pipeline_sha256": sha256(Path(__file__).resolve()),
        "loader_sha256": sha256(Path(__file__).with_name("io_panel.py")),
        "source_provenance_note": "El SHA identifica el archivo recibido, no valida sus constructos ni fuentes declaradas.",
        "paper_target": "data_ciro/EoG_latex_source.pdf; DOCX is a related anonymized version.",
        "seed": SEED,
        "dml_outer_folds": 5,
        "dml_tuning_note": "LassoCV interior por filas; especificacion reconstruida, no confirmada como original.",
        "generated_outputs": sorted(path.name for path in output_dir.glob("*.csv")),
    }
    (output_dir / "run_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT,
                        help="Excel fuente recibido (por defecto, data/TESIS_PhD2 - DICOTOMICA.xlsx)")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT,
                        help="Directorio de resultados reconstruidos; no modifica datos fuente")
    parser.add_argument("--skip-source-hash-check", action="store_true",
                        help="Permite otro Excel; el resultado no será atribuible al archivo archivado")
    args = parser.parse_args()
    run(args.input.resolve(), args.output_dir.resolve(),
        verify_hash=not args.skip_source_hash_check and args.input.resolve() == DEFAULT_INPUT.resolve())
    print(f"Pipeline reconstruido. Resultados en: {args.output_dir.resolve()}")
    print("Revisa reconstruction_coverage.csv: no todos los resultados del PDF son reproducibles con los insumos preservados.")


if __name__ == "__main__":
    main()
