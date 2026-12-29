"""RDD municipal 2015--2022: experiencia y piloto de continuidad partidaria.

Uso::

    python3 src/06_rdd_analysis.py --mode incumbent_party [--band H]
    python3 src/06_rdd_analysis.py --mode experience_binary [--band H]
    python3 src/06_rdd_analysis.py --mode experience_continuous [--band H]
    python3 src/06_rdd_analysis.py --mode national_vs_regional

``incumbent_party`` es un ``PILOT_STRESS_TEST`` de continuidad del partido, no
una medida de experiencia del alcalde. Las funciones de construccion y estimacion
son deliberadamente independientes de los archivos para poder probarlas en memoria.
No se escriben datos intermedios ni procesados: solo reportes del modo solicitado.

Compatibilidad: se conserva rdrobust 2.0.0, sin actualizacion; la sensibilidad
de versiones se documenta en ``reports/rdd_robustness_versions.md``.
"""
from __future__ import annotations

import argparse
import importlib.util
import sys
import warnings
from pathlib import Path
from typing import Iterable, Mapping, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from common import INTERIM, PROCESSED, REPORTS  # noqa: E402


def _load_compute_running_var():
    """Import the phase-2 implementation without using its numeric module name."""
    path = ROOT / "src" / "03_electoral_rdd.py"
    spec = importlib.util.spec_from_file_location("electoral_rdd_phase2", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"No se puede importar {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.compute_running_var


compute_running_var = _load_compute_running_var()

MODES = (
    "experience_binary",
    "experience_continuous",
    "incumbent_party",
    "national_vs_regional",
)
PILOT_LABEL = "PILOT_STRESS_TEST"
PILOT_NOTE = (
    "PILOT_STRESS_TEST: continuidad partidaria; NO mide experiencia del alcalde."
)
OUTCOMES = (
    "exec_rate_capital",
    "log_devengado_capital_real",
    "log_pim_capital_real",
    "log_pim_to_pia_capital",
    "pim_to_pia_capital",
    "exec_rate_total",
    "personal_planilla_homogeneo",
    "personal_locacion_servicios",
)
MEF_OUTCOMES = (
    "exec_rate_capital",
    "log_devengado_capital_real",
    "log_pim_capital_real",
    "log_pim_to_pia_capital",
    "pim_to_pia_capital",
    "exec_rate_total",
)
# Salvaguarda, no filtro: los outcomes MEF nunca usan no-respuesta RENAMU para
# seleccionar filas. La atricion 2022 se estudia como balance y sensibilidad temporal.
RENAMU_ATTENTION_2022_FLAG = True
TERM_YEARS = (1, 2, 3, 4)
CAPACITY_COLUMN_CANDIDATES = {
    "pre_personal_planilla_homogeneo": ("pre_personal_planilla_homogeneo",),
    "pre_share_profesional_directivo": (
        "pre_share_profesional_directivo",
        "pre_share_profesional_directivos",
        "pre_share_profesional_directivo_renamu",
        "pre_profesional_directivo_share",
        "pre_personal_profesional_directivo_share",
        "pre_share_profesional",
    ),
}


def _normalise_ubigeo(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    if "ubigeo_inei" in out.columns:
        # INEI codes are identifiers, never integer-valued measurements.
        out["ubigeo_inei"] = (
            out["ubigeo_inei"]
            .astype("string")
            .str.strip()
            .str.replace(r"\.0$", "", regex=True)
            .str.zfill(6)
        )
    return out


def _require_columns(frame: pd.DataFrame, columns: Iterable[str]) -> None:
    missing = sorted(set(columns).difference(frame.columns))
    if missing:
        raise ValueError(f"Faltan columnas requeridas: {', '.join(missing)}")


def _finite(series: pd.Series) -> pd.Series:
    values = pd.to_numeric(series, errors="coerce")
    return values.where(np.isfinite(values))


def build_incumbent_running_var(
    onpe: pd.DataFrame,
    election_years: Sequence[int] = (2014, 2018),
    previous_elections: Mapping[int, int] | None = None,
) -> pd.DataFrame:
    """Build the signed score for the party-continuity pilot.

    The winner at ``t-1`` is obtained by pivoting ``partido_1ro``. At election
    ``t``, +margin means that this party finished first, -margin that it finished
    second, and NaN that it was absent from the top two (or no prior winner exists).
    ``treated`` is 1/0 for those two cases, respectively. Party labels are compared
    exactly after trimming; no party-name recoding is invented here. With multiple
    elections, ``eleccion`` is an alias of ``anio_eleccion`` for panel joins.
    """
    required = (
        "ubigeo_inei",
        "anio_eleccion",
        "partido_1ro",
        "partido_2do",
        "margin_of_victory",
    )
    _require_columns(onpe, required)
    previous = previous_elections or {2014: 2010, 2018: 2014}
    targets = [int(year) for year in election_years]
    unknown = set(targets).difference(previous)
    if unknown:
        raise ValueError(f"Sin eleccion previa definida para: {sorted(unknown)}")
    source = _normalise_ubigeo(onpe)
    source["anio_eleccion"] = pd.to_numeric(
        source["anio_eleccion"], errors="coerce"
    ).astype("Int64")
    keys = ["ubigeo_inei", "anio_eleccion"]
    if source.duplicated(keys).any():
        duplicated = source.loc[source.duplicated(keys, keep=False), keys]
        raise ValueError(
            "ONPE debe ser unico por ubigeo_inei/anio_eleccion; duplicados: "
            + duplicated.astype(str).agg("/".join, axis=1).head(5).tolist().__str__()
        )
    unmapped = source["ubigeo_inei"].isna()
    if unmapped.any():
        warnings.warn(
            f"Se omiten {int(unmapped.sum())} filas ONPE sin ubigeo_inei mapeado",
            stacklevel=2,
        )
        source = source.loc[~unmapped].copy()
    if source["anio_eleccion"].isna().any():
        raise ValueError("Hay claves anio_eleccion faltantes en ONPE")

    winners = source.pivot(
        index="ubigeo_inei", columns="anio_eleccion", values="partido_1ro"
    )
    needed_years = set(targets).union(previous[year] for year in targets)
    absent_years = needed_years.difference(winners.columns)
    if absent_years:
        raise ValueError(f"Faltan elecciones ONPE para el pivote: {sorted(absent_years)}")

    selected = source.loc[source["anio_eleccion"].isin(targets)].copy()
    selected["margin_of_victory"] = _finite(selected["margin_of_victory"])
    first = selected["partido_1ro"].astype("string").str.strip()
    second = selected["partido_2do"].astype("string").str.strip()
    first = first.mask(first.eq(""))
    second = second.mask(second.eq(""))
    selected["partido_ganador_previo"] = pd.Series(pd.NA, index=selected.index, dtype="string")
    incumbent_won = pd.Series(False, index=selected.index)
    incumbent_second = pd.Series(False, index=selected.index)
    for year in targets:
        at_year = selected["anio_eleccion"].eq(year)
        if not at_year.any():
            continue
        prior = winners[int(previous[year])].astype("string").str.strip().replace("", pd.NA)
        mapped = selected.loc[at_year, "ubigeo_inei"].map(prior).astype("string")
        selected.loc[at_year, "partido_ganador_previo"] = mapped
        prior_for_row = selected["partido_ganador_previo"]
        incumbent_won |= at_year & first.eq(prior_for_row).fillna(False)
        incumbent_second |= at_year & second.eq(prior_for_row).fillna(False)
    if (incumbent_won & incumbent_second).any():
        raise ValueError("El partido previo no puede ser primero y segundo a la vez")

    margin = selected["margin_of_victory"]
    selected["treated"] = np.select(
        [incumbent_won, incumbent_second], [1.0, 0.0], default=np.nan
    )
    selected["running_var"] = np.select(
        [incumbent_won, incumbent_second], [margin, -margin], default=np.nan
    )
    selected["incumbent_party_top2"] = (incumbent_won | incumbent_second).astype(int)
    selected["eleccion"] = selected["anio_eleccion"]
    return selected.sort_values(["anio_eleccion", "ubigeo_inei"]).reset_index(drop=True)


def build_experience_running_var(onpe: pd.DataFrame) -> pd.DataFrame:
    """Return 2014/2018 elections with the phase-2 experience score.

    Both experience modes share this well-defined signed-margin construction.
    ``experience_binary`` additionally requires a genuinely binary contrast.
    """
    _require_columns(
        onpe,
        (
            "ubigeo_inei",
            "anio_eleccion",
            "margin_of_victory",
            "exp_winner",
            "exp_runnerup",
        ),
    )
    out = _normalise_ubigeo(onpe)
    out["anio_eleccion"] = pd.to_numeric(out["anio_eleccion"], errors="coerce")
    out = out.loc[out["anio_eleccion"].isin((2014, 2018))].copy()
    keys = ["ubigeo_inei", "anio_eleccion"]
    if out["ubigeo_inei"].isna().any():
        warnings.warn("Se omiten filas ONPE sin ubigeo_inei mapeado", stacklevel=2)
        out = out.loc[out["ubigeo_inei"].notna()].copy()
    if out.duplicated(keys).any() or out["anio_eleccion"].isna().any():
        raise ValueError("ONPE 2014/2018 debe tener claves distrito-eleccion unicas y eleccion completa")
    out["margin_of_victory"] = _finite(out["margin_of_victory"])
    # Imported from src/03_electoral_rdd.py; it sets ties and missing values to NaN.
    out["running_var"] = compute_running_var(
        out["margin_of_victory"], out["exp_winner"], out["exp_runnerup"]
    )
    valid = out["running_var"].notna()
    if not valid.any():
        raise ValueError(
            "NO_DISPONIBLE: exp_winner/exp_runnerup estan vacios o empatados; faltan CVs JNE"
        )
    out["treated"] = (out["running_var"] > 0).where(valid).astype(float)
    out["eleccion"] = out["anio_eleccion"]
    return out.sort_values(["anio_eleccion", "ubigeo_inei"]).reset_index(drop=True)


def filter_onpe_jne(
    frame: pd.DataFrame, exclude_mismatch: bool = False
) -> pd.DataFrame:
    """Exclude only explicit mismatches; retain missing/other statuses by default."""
    if not exclude_mismatch:
        return frame.copy()
    if "onpe_jne_status" not in frame.columns:
        raise ValueError("No se puede excluir mismatch: falta onpe_jne_status")
    return frame.loc[
        ~frame["onpe_jne_status"].astype("string").str.strip().str.lower().eq("mismatch")
    ].copy()


def _scalar(value: object, index: int | str = 0) -> float:
    try:
        array = np.asarray(value, dtype=float).reshape(-1)
        if isinstance(index, str):
            return float(value.loc[index])  # type: ignore[union-attr]
        return float(array[index])
    except (IndexError, TypeError, ValueError):
        return np.nan


def _positive_bandwidth(value: object) -> float:
    array = np.asarray(value, dtype=float).reshape(-1)
    if len(array) == 0 or not np.isfinite(array[0]) or array[0] <= 0:
        raise ValueError("rdrobust no devolvio un ancho de banda MSE valido")
    return float(array[0])


def _estimation_sample(
    data: pd.DataFrame,
    outcome: str,
    score: str,
    cluster: str | None,
    cutoff: float,
    bandwidth: float | None,
) -> pd.DataFrame:
    columns = [outcome, score] + ([cluster] if cluster else [])
    sample = data[columns].copy()
    sample[outcome] = _finite(sample[outcome])
    sample[score] = _finite(sample[score])
    # En particular, no anadir aqui columnas RENAMU ni missing_renamu_2022:
    # la atricion de 79 distritos en 2022 no define la muestra de outcomes MEF.
    sample = sample.dropna(subset=columns)
    if bandwidth is not None:
        sample = sample.loc[(sample[score] - cutoff).abs() <= bandwidth + 1e-12]
    return sample


def _fit_rdrobust(
    sample: pd.DataFrame,
    outcome: str,
    score: str,
    cutoff: float,
    p: int,
    bandwidth: float | None,
    cluster: str | None,
):
    from rdrobust import rdrobust

    kwargs = {}
    if cluster:
        kwargs.update(cluster=sample[cluster].astype(str).to_numpy(), vce="cr1")
    return rdrobust(
        y=sample[outcome].to_numpy(dtype=float),
        x=sample[score].to_numpy(dtype=float),
        c=float(cutoff),
        p=int(p),
        h=bandwidth,
        kernel="triangular",
        bwselect="mserd",
        **kwargs,
    )


def _result_row(
    fit,
    sample: pd.DataFrame,
    score: str,
    cutoff: float,
    p: int,
    bandwidth: float,
    cluster: str | None,
    bandwidth_source: str,
) -> dict[str, object]:
    estimate = _scalar(fit.Estimate["tau.us"])
    bias_corrected = _scalar(fit.Estimate["tau.bc"])
    conventional_se = _scalar(fit.Estimate["se.us"])
    robust_se = _scalar(fit.Estimate["se.rb"])
    return {
        "estimate": estimate,
        "tau_us": estimate,
        "coef": estimate,
        "estimate_bc": bias_corrected,
        "tau_bc": bias_corrected,
        "se": robust_se,
        "se_conventional": conventional_se,
        "se_robust": robust_se,
        "p_value": _scalar(fit.pv, 2),
        "p_value_robust": _scalar(fit.pv, 2),
        "ci_low": _scalar(fit.ci.iloc[2, 0]),
        "ci_high": _scalar(fit.ci.iloc[2, 1]),
        "bandwidth": float(bandwidth),
        "h_mse": (
            float(bandwidth)
            if bandwidth_source == "h_mse"
            else np.nan
        ),
        "h_left": _scalar(fit.bws.loc["h", "left"]),
        "h_right": _scalar(fit.bws.loc["h", "right"]),
        "b_left": _scalar(fit.bws.loc["b", "left"]),
        "b_right": _scalar(fit.bws.loc["b", "right"]),
        "bandwidth_source": bandwidth_source,
        "bandwidth_rule": "mserd",
        "cutoff": float(cutoff),
        "p": int(p),
        "q": int(fit.q),
        "kernel": "triangular",
        "cluster": cluster or "none",
        "vce": "cr1" if cluster else "nn",
        "n": int(len(sample)),
        "n_left": int(np.asarray(fit.N).reshape(-1)[0]),
        "n_right": int(np.asarray(fit.N).reshape(-1)[1]),
        "n_effective_left": int(np.asarray(fit.N_h).reshape(-1)[0]),
        "n_effective_right": int(np.asarray(fit.N_h).reshape(-1)[1]),
        "n_left_total": int((sample[score] < cutoff).sum()),
        "n_right_total": int((sample[score] >= cutoff).sum()),
        "n_clusters": int(sample[cluster].nunique()) if cluster else 0,
        "status": "OK",
        "error": "",
    }


def run_rdd_estimate(
    data: pd.DataFrame | pd.Series | np.ndarray | None = None,
    outcome: str | pd.Series | np.ndarray = "outcome",
    score: str = "running_var",
    cluster: str | pd.Series | np.ndarray | None = None,
    bandwidth: float | None = None,
    band: float | None = None,
    cutoff: float = 0.0,
    p: int = 1,
    y: pd.Series | np.ndarray | None = None,
    x: pd.Series | np.ndarray | None = None,
    **metadata: object,
) -> dict[str, object]:
    """Estimate a sharp RD with rdrobust, triangular kernel and MSE bandwidth.

    Preferred input is a DataFrame plus ``outcome=`` and ``score=`` column names.
    Array input is also supported as ``run_rdd_estimate(y, x)`` (or ``y=, x=``).
    With ``bandwidth=None``, rdrobust selects and uses its MSE-optimal bandwidth.
    ``cluster`` names a column, or supplies an array for array input. All non-finite
    outcome/score values and rows missing a requested cluster are excluded. Errors
    return a row with ``status='ERROR'`` rather than stopping a
    multi-outcome report; tests can inspect the same numeric result directly.
    """
    if band is not None:
        if bandwidth is not None and not np.isclose(bandwidth, band):
            raise ValueError("band y bandwidth no pueden ser distintos")
        bandwidth = band
    if bandwidth is not None and (not np.isfinite(bandwidth) or bandwidth <= 0):
        raise ValueError("El ancho de banda debe ser finito y positivo")
    if p not in (1, 2):
        raise ValueError("Este reporte admite p=1 o p=2")
    if y is not None or x is not None:
        if data is not None or y is None or x is None:
            raise ValueError("y y x deben proporcionarse juntos, sin data posicional")
        return run_rdd_estimate(
            np.asarray(y),
            np.asarray(x),
            cluster=cluster,
            bandwidth=bandwidth,
            cutoff=cutoff,
            p=p,
            **metadata,
        )
    if data is None:
        raise ValueError("Proporcione un DataFrame o y=/x=")
    cluster_name: str | None
    if isinstance(data, pd.DataFrame):
        if not isinstance(outcome, str) or not isinstance(score, str):
            raise TypeError("Con DataFrame, outcome y score deben ser nombres de columnas")
        _require_columns(data, [outcome, score])
        if isinstance(cluster, str):
            _require_columns(data, [cluster])
            cluster_name = cluster
        elif cluster is None:
            cluster_name = None
        else:
            work = data.copy()
            cluster_name = "_rdd_cluster"
            work[cluster_name] = np.asarray(cluster).reshape(-1)
            data = work
        sample = _estimation_sample(data, outcome, score, cluster_name, cutoff, bandwidth)
    else:
        y_values = np.asarray(data, dtype=float).reshape(-1)
        x_values = np.asarray(outcome, dtype=float).reshape(-1)
        if len(y_values) != len(x_values):
            raise ValueError("y y x deben tener la misma longitud")
        cluster_name = "_rdd_cluster" if cluster is not None and not isinstance(cluster, str) else None
        work = pd.DataFrame({"_rdd_y": y_values, "_rdd_x": x_values})
        if cluster_name:
            if len(np.asarray(cluster).reshape(-1)) != len(work):
                raise ValueError("cluster debe tener la misma longitud que y")
            work[cluster_name] = np.asarray(cluster).reshape(-1)
        outcome, score = "_rdd_y", "_rdd_x"
        sample = _estimation_sample(work, outcome, score, cluster_name, cutoff, bandwidth)
    sample = sample.reset_index(drop=True)
    base: dict[str, object] = {
        "outcome": outcome,
        "cutoff": cutoff,
        "p": p,
        "cluster": cluster_name or "none",
        **metadata,
    }
    if len(sample) < 10 or sample[score].nunique() < 5:
        return {**base, "n": len(sample), "status": "ERROR", "error": "Muestra o soporte insuficiente"}
    if not ((sample[score] < cutoff).any() and (sample[score] > cutoff).any()):
        return {**base, "n": len(sample), "status": "ERROR", "error": "No hay observaciones a ambos lados estrictos del corte"}
    if cluster_name and sample[cluster_name].nunique() < 3:
        return {**base, "n": len(sample), "status": "ERROR", "error": "Menos de tres clusters"}
    try:
        if bandwidth is None:
            fit = _fit_rdrobust(sample, outcome, score, cutoff, p, None, cluster_name)
            h_mse = _positive_bandwidth(fit.bws.loc["h", "left"])
            source = "h_mse"
            # The fit already used exactly this selector, so avoid a second estimate.
            selected = fit
        else:
            h_mse = float(bandwidth)
            source = "fixed"
            selected = _fit_rdrobust(sample, outcome, score, cutoff, p, h_mse, cluster_name)
        return {
            **base,
            **_result_row(
                selected,
                sample,
                score,
                cutoff,
                p,
                h_mse,
                cluster_name,
                source,
            ),
        }
    except Exception as exc:  # rdrobust errors are reported per estimand.
        return {**base, "n": len(sample), "status": "ERROR", "error": str(exc)[:500]}


def mse_bandwidth(
    data: pd.DataFrame,
    outcome: str,
    score: str = "running_var",
    cluster: str | None = None,
    cutoff: float = 0.0,
    p: int = 1,
) -> float:
    """Select one common MSE-optimal bandwidth, or return NaN with a warning."""
    if outcome not in data.columns:
        return np.nan
    result = run_rdd_estimate(data, outcome, score, cluster, cutoff=cutoff, p=p)
    if result.get("status") != "OK":
        return np.nan
    return float(result["bandwidth"])


def assemble_analysis_data(
    elections: pd.DataFrame,
    panel: pd.DataFrame,
    pre: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Attach outcomes as (mandate means, district-election-term-year rows).

    No outcome is fabricated. Only requested columns present in ``panel`` are
    returned. Pre-election levels/deltas are attached to both views when supplied.
    """
    _require_columns(elections, ["ubigeo_inei", "anio_eleccion"])
    _require_columns(panel, ["ubigeo_inei", "eleccion", "anio"])
    keys = ["ubigeo_inei", "anio_eleccion"]
    base = _normalise_ubigeo(elections)
    if base.duplicated(keys).any():
        raise ValueError("La base electoral tiene duplicados distrito-eleccion")
    panel = _normalise_ubigeo(panel)
    panel["eleccion"] = pd.to_numeric(panel["eleccion"], errors="coerce").astype("Int64")
    panel["anio"] = pd.to_numeric(panel["anio"], errors="coerce").astype("Int64")
    panel = panel.loc[panel["eleccion"].isin((2014, 2018))].copy()
    if "term_year" in panel.columns:
        panel["term_year"] = pd.to_numeric(panel["term_year"], errors="coerce")
        panel = panel.loc[panel["term_year"].isin(TERM_YEARS)]
    if panel.duplicated(["ubigeo_inei", "eleccion", "anio"]).any():
        raise ValueError("El panel tiene duplicados distrito-eleccion-anio")
    if pre is not None and len(pre):
        _require_columns(pre, ["ubigeo_inei", "eleccion"])
        covariates = _normalise_ubigeo(pre).copy()
        covariates["eleccion"] = pd.to_numeric(covariates["eleccion"], errors="coerce").astype("Int64")
        if covariates.duplicated(["ubigeo_inei", "eleccion"]).any():
            raise ValueError("Covariables pre tienen duplicados distrito-eleccion")
        base = base.merge(
            covariates,
            left_on=["ubigeo_inei", "anio_eleccion"],
            right_on=["ubigeo_inei", "eleccion"],
            how="left",
            validate="one_to_one",
            suffixes=("", "_pre"),
        )
        base = base.drop(columns=[column for column in ("eleccion", "eleccion_pre") if column in base.columns])
    outcome_columns = [column for column in OUTCOMES if column in panel.columns]
    if "personal_locacion_servicios" in outcome_columns:
        # RENAMU locacion is comparable only in calendar years 2015--2018.
        panel["personal_locacion_servicios"] = panel[
            "personal_locacion_servicios"
        ].where(panel["anio"].between(2015, 2018))
    merge_columns = ["ubigeo_inei", "eleccion", "anio"] + outcome_columns
    if "term_year" in panel.columns:
        merge_columns.append("term_year")
    # Calendar year identifies which outcomes contribute to a temporal window.
    # ``no2022`` recomputes the mean over 2019--2021 for the second mandate;
    # it does not discard the whole mandate just because it contains 2022.
    calendar = panel.groupby(["ubigeo_inei", "eleccion"], as_index=False)["anio"].agg(
        lambda values: ";".join(str(int(year)) for year in sorted(set(values.dropna())))
    ).rename(columns={"anio": "_mandate_years"})
    no2022_means = (
        panel.loc[panel["anio"].ne(2022)]
        .groupby(["ubigeo_inei", "eleccion"], as_index=False)[outcome_columns]
        .mean(numeric_only=True)
        if outcome_columns
        else panel[["ubigeo_inei", "eleccion"]].drop_duplicates()
    )
    if outcome_columns:
        no2022_means = no2022_means.rename(
            columns={column: f"_no2022_{column}" for column in outcome_columns}
        )
        no2022_means = no2022_means.merge(
            calendar, on=["ubigeo_inei", "eleccion"], how="left", validate="one_to_one"
        )
        base = base.merge(
            no2022_means,
            left_on=["ubigeo_inei", "anio_eleccion"],
            right_on=["ubigeo_inei", "eleccion"],
            how="left",
            validate="one_to_one",
        )
        if "eleccion" in base.columns:
            base = base.drop(columns="eleccion")
    term = base.merge(
        panel[merge_columns],
        left_on=["ubigeo_inei", "anio_eleccion"],
        right_on=["ubigeo_inei", "eleccion"],
        how="left",
        validate="one_to_many",
        suffixes=("", "_panel"),
    )
    means = (
        panel.groupby(["ubigeo_inei", "eleccion"], as_index=False)[outcome_columns]
        .mean(numeric_only=True)
        if outcome_columns
        else panel[["ubigeo_inei", "eleccion"]].drop_duplicates()
    )
    mandate = base.merge(
        means,
        left_on=["ubigeo_inei", "anio_eleccion"],
        right_on=["ubigeo_inei", "eleccion"],
        how="left",
        validate="one_to_one",
        suffixes=("", "_panel"),
    )
    for frame in (mandate, term):
        election_columns = [column for column in ("eleccion", "eleccion_x", "eleccion_y") if column in frame.columns]
        if election_columns:
            election_value = frame[election_columns].bfill(axis=1).iloc[:, 0]
            frame["anio_eleccion"] = frame["anio_eleccion"].where(
                frame["anio_eleccion"].notna(), election_value
            )
            frame.drop(columns=election_columns, inplace=True)
    if "anio_panel" in term.columns:
        term.rename(columns={"anio_panel": "anio"}, inplace=True)
    return mandate, term


def outcome_sample(
    frame: pd.DataFrame,
    outcome: str,
    term_year: int | None = None,
    election: int | None = None,
    exclude_2022: bool = False,
    preserve_mef_despite_renamu_attrition: bool = RENAMU_ATTENTION_2022_FLAG,
) -> pd.DataFrame:
    """Apply temporal restrictions without imputing or filtering by RENAMU.

    ``preserve_mef_despite_renamu_attrition`` is an explicit guard for MEF outcomes.
    Disabling it cannot opt into RENAMU listwise deletion: MEF sample membership
    never depends on ``personal_*`` or ``missing_renamu_2022``. The estimator later
    drops missing values only for its own outcome, score and requested cluster.
    ``exclude_2022`` is a temporal sensitivity (2015--2021 vs 2015--2022), not an
    attrition filter; mandate means are recomputed over the remaining calendar years.
    """
    del preserve_mef_despite_renamu_attrition  # RENAMU filtering is never allowed.
    if outcome not in frame.columns:
        return frame.iloc[0:0].copy()
    out = frame
    if term_year is not None:
        if "term_year" not in out.columns:
            return out.iloc[0:0].copy()
        out = out.loc[pd.to_numeric(out["term_year"], errors="coerce").eq(term_year)]
    if election is not None and "anio_eleccion" in out.columns:
        out = out.loc[pd.to_numeric(out["anio_eleccion"], errors="coerce").eq(election)]
    if outcome == "personal_locacion_servicios":
        # Defensa en profundidad: filas anuales usan el calendario; los promedios
        # de mandato solo pueden provenir de eleccion 2014 (panel 2015--2018).
        if "anio" in out.columns:
            out = out.loc[pd.to_numeric(out["anio"], errors="coerce").between(2015, 2018)]
        elif "anio_eleccion" in out.columns:
            out = out.loc[pd.to_numeric(out["anio_eleccion"], errors="coerce").eq(2014)]
        else:
            return out.iloc[0:0].copy()
    if exclude_2022:
        no2022 = f"_no2022_{outcome}"
        if no2022 in out.columns and term_year is None:
            out = out.copy()
            out[outcome] = out[no2022]
        elif "anio" in out.columns:
            out = out.loc[pd.to_numeric(out["anio"], errors="coerce").ne(2022)]
    return out.copy()


def outcome_availability(columns: Iterable[str], mode: str) -> pd.DataFrame:
    available = set(columns)
    rows = []
    for outcome in OUTCOMES:
        rows.append(
            {
                "mode": mode,
                "outcome": outcome,
                "status": "DISPONIBLE" if outcome in available else "NO_DISPONIBLE",
                "detalle": (
                    "promedio del mandato y desagregacion term_year 1-4"
                    if outcome in available
                    else "columna ausente en master_panel; outcome omitido, no imputado"
                ),
            }
        )
    return pd.DataFrame(rows)


def run_outcome_models(
    mandate: pd.DataFrame,
    term: pd.DataFrame,
    outcomes: Iterable[str] = OUTCOMES,
    band: float | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Main estimates: mandate means and one estimate for each term year 1--4."""
    mandate_rows: list[dict[str, object]] = []
    term_rows: list[dict[str, object]] = []
    for outcome in outcomes:
        if outcome not in mandate.columns:
            mandate_rows.append(
                {
                    "outcome": outcome,
                    "sample": "mandate_mean",
                    "status": "NO_DISPONIBLE",
                    "error": "columna ausente en master_panel; no se imputa",
                }
            )
            continue
        if outcome == "personal_locacion_servicios":
            mean_sample = outcome_sample(mandate, outcome, election=2014)
        else:
            mean_sample = outcome_sample(mandate, outcome)
        result = run_rdd_estimate(
            mean_sample,
            outcome,
            cluster="ubigeo_inei",
            bandwidth=band,
            sample="mandate_mean",
        )
        if result.get("status") == "OK" and band is None:
            result["bandwidth_source"] = "h_mse"
        elif band is not None:
            result["bandwidth_source"] = "cli_fixed"
        mandate_rows.append(result)
        for year in TERM_YEARS:
            sample = outcome_sample(term, outcome, term_year=year)
            result = run_rdd_estimate(
                sample,
                outcome,
                cluster="ubigeo_inei",
                bandwidth=band,
                sample="term_year",
                term_year=year,
            )
            if band is not None:
                result["bandwidth_source"] = "cli_fixed"
            term_rows.append(result)
    return pd.DataFrame(mandate_rows), pd.DataFrame(term_rows)


def run_density_test(
    running_var: pd.Series | np.ndarray | Iterable[float],
    **metadata: object,
) -> dict[str, object]:
    """Cattaneo--Jansson--Ma manipulation test using rddensity's triangular kernel."""
    values = pd.to_numeric(pd.Series(running_var), errors="coerce").to_numpy(dtype=float)
    values = values[np.isfinite(values)]
    row: dict[str, object] = {**metadata, "n": len(values), "kernel": "triangular"}
    if len(values) < 30 or not ((values < 0).any() and (values > 0).any()):
        return {**row, "status": "ERROR", "error": "Se requieren al menos 30 observaciones y ambos lados del corte"}
    try:
        from rddensity import rddensity

        result = rddensity(values, c=0.0, p=2, kernel="triangular")
        if hasattr(result, "test"):
            test = result.test
            statistic = _scalar(test["t_jk"])
            p_value = _scalar(test["p_jk"])
        else:  # Compatibility with rddensity 3.x's historical attributes.
            statistic = _scalar(result.T)
            p_value = _scalar(result.pv)
        return {
            **row,
            "statistic": statistic,
            "p_value": p_value,
            "bandwidth_left": _scalar(result.h, 0),
            "bandwidth_right": _scalar(result.h, 1),
            "status": "OK",
            "error": "",
        }
    except Exception as exc:
        return {**row, "status": "ERROR", "error": str(exc)[:500]}


def renamu_2022_missing_by_election(panel: pd.DataFrame) -> pd.DataFrame:
    """Return the 2022 RENAMU non-response indicator at district-election level.

    This indicator is used for balance diagnostics, never to select MEF outcome
    rows. Missing 2022 district-election rows are an error, not non-response.
    """
    _require_columns(
        panel, ["ubigeo_inei", "eleccion", "anio", "personal_planilla_homogeneo"]
    )
    year = pd.to_numeric(panel["anio"], errors="coerce")
    y22 = panel.loc[year.eq(2022)].copy()
    if y22.empty:
        raise ValueError("No hay anio 2022 para diagnosticar atricion RENAMU")
    if y22.duplicated(["ubigeo_inei", "eleccion"]).any():
        raise ValueError("Panel 2022 duplicado por distrito-eleccion")
    out = y22[["ubigeo_inei", "eleccion"]].copy()
    out["missing_renamu_2022"] = y22["personal_planilla_homogeneo"].isna().astype(int)
    return out


def run_validity(
    elections: pd.DataFrame,
    pre: pd.DataFrame | None,
    panel: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Density, pre-treatment balance and RENAMU-2022 attrition diagnostics.

    ``missing_renamu_2022`` is a district-level non-response indicator (1 for the
    79 documented districts without RENAMU payroll in 2022). It is not a treatment
    covariate measured before the election; its RD comparison diagnoses selection
    into 2022 non-response and never removes observations from outcome models.
    By-election attrition is emitted only where that election has a 2022 mandate.
    """
    density_rows = []
    for scope, selected in [
        ("2014", elections.loc[elections["anio_eleccion"].eq(2014)]),
        ("2018", elections.loc[elections["anio_eleccion"].eq(2018)]),
        ("pooled", elections),
    ]:
        for sample, excluded in (("all", False), ("exclude_mismatch", True)):
            filtered = filter_onpe_jne(selected, exclude_mismatch=excluded)
            density_rows.append(
                run_density_test(
                    filtered["running_var"],
                    election=scope,
                    sample=sample,
                    mismatch_excluded=excluded,
                )
            )
    if pre is None or pre.empty:
        balance = pd.DataFrame(
            [{"status": "NO_DISPONIBLE", "error": "Falta rdd_pre_treatment_covariates.parquet"}]
        )
    else:
        keys = ["ubigeo_inei", "anio_eleccion"]
        covariates = _normalise_ubigeo(pre)
        _require_columns(covariates, ["ubigeo_inei", "eleccion"])
        if covariates.duplicated(["ubigeo_inei", "eleccion"]).any():
            raise ValueError("Covariables pre duplicadas distrito-eleccion")
        joined = elections.merge(
            covariates,
            left_on=keys,
            right_on=["ubigeo_inei", "eleccion"],
            how="left",
            validate="one_to_one",
            suffixes=("", "_pre"),
        )
        ignored = {"pre_anio", "pre_term_year", "pre_anio_referencia"}
        covariate_columns = [
            column
            for column in joined.columns
            if (column.startswith("pre_") or column.startswith("delta_"))
            and column not in ignored
            and pd.api.types.is_numeric_dtype(joined[column])
        ]
        balance_rows = []
        for scope, selected in [
            ("2014", joined.loc[joined["anio_eleccion"].eq(2014)]),
            ("2018", joined.loc[joined["anio_eleccion"].eq(2018)]),
            ("pooled", joined),
        ]:
            for covariate in covariate_columns:
                measure = "trend_delta" if covariate.startswith("delta_") else "pre_level"
                result = run_rdd_estimate(
                    selected,
                    covariate,
                    cluster="ubigeo_inei" if scope == "pooled" else None,
                    election=scope,
                    covariate=covariate,
                    measure=measure,
                )
                balance_rows.append(result)
        if not any(column.startswith("delta_") for column in covariate_columns):
            balance_rows.append(
                {
                    "election": "pooled",
                    "covariate": "delta_*",
                    "measure": "trend_delta",
                    "status": "NO_DISPONIBLE",
                    "error": "No hay columnas delta_* en covariables pre; tendencias omitidas",
                }
            )
        balance = pd.DataFrame(balance_rows)
    attrition_columns = {"ubigeo_inei", "eleccion", "anio", "personal_planilla_homogeneo"}
    if panel is not None and attrition_columns.issubset(panel.columns):
        attrition = renamu_2022_missing_by_election(panel)
        joined = elections.merge(
            attrition,
            left_on=["ubigeo_inei", "anio_eleccion"],
            right_on=["ubigeo_inei", "eleccion"],
            how="left",
            validate="one_to_one",
            suffixes=("", "_attrition"),
        )
        # ONPE incluye claves fuera de Gate 0. Sin panel 2022 no se imputa su
        # no-respuesta: el propio balance omite solo esos NaN, nunca outcomes MEF.
        attrition_rows = []
        # Only elections observed in the electoral input; a whole missing election
        # is not an empty RD sample (in the pilot only 2018 has a 2022 outcome).
        scopes = [
            (str(election), joined.loc[joined["anio_eleccion"].eq(election)])
            for election in sorted(joined["anio_eleccion"].dropna().unique())
        ]
        scopes.append(("pooled", joined))
        for scope, selected in scopes:
            if scope != "pooled" and selected["missing_renamu_2022"].notna().sum() == 0:
                # No panel-year 2022 belongs to this election; no attrition RD exists.
                continue
            result = run_rdd_estimate(
                selected,
                "missing_renamu_2022",
                cluster="ubigeo_inei" if scope == "pooled" else None,
                election=scope,
                covariate="missing_renamu_2022",
                measure="renamu_2022_nonresponse",
            )
            result["n_nonresponse"] = int(selected["missing_renamu_2022"].sum())
            result["n_attrition_unavailable"] = int(
                selected["missing_renamu_2022"].isna().sum()
            )
            attrition_rows.append(result)
        balance = pd.concat([balance, pd.DataFrame(attrition_rows)], ignore_index=True)
    elif panel is not None:
        balance = pd.concat(
            [
                balance,
                pd.DataFrame(
                    [
                        {
                            "covariate": "missing_renamu_2022",
                            "measure": "renamu_2022_nonresponse",
                            "status": "NO_DISPONIBLE",
                            "error": "Faltan columnas del panel para identificar RENAMU 2022",
                        }
                    ]
                ),
            ],
            ignore_index=True,
        )
    return pd.DataFrame(density_rows), _add_n_effective_total(balance)


def _add_n_effective_total(balance: pd.DataFrame) -> pd.DataFrame:
    """Expose the effective (kernel-weighted) sample next to the total `n`.

    `rdrobust` reports `n` (all rows in the estimation frame) and the local
    `N_h` left/right inside the bandwidth. Adding `n_effective_total` makes the
    effective sample visible in the balance Markdown without hiding `n`.
    """
    out = balance.copy()
    if {"n_effective_left", "n_effective_right"}.issubset(out.columns):
        out["n_effective_total"] = (
            pd.to_numeric(out["n_effective_left"], errors="coerce")
            + pd.to_numeric(out["n_effective_right"], errors="coerce")
        )
    return out


def add_capacity_splits(
    frame: pd.DataFrame,
    candidates: Mapping[str, Sequence[str]] = CAPACITY_COLUMN_CANDIDATES,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Add within-election median splits using only observed RENAMU references."""
    out = frame.copy()
    rows = []
    for name, alternatives in candidates.items():
        source = next((column for column in alternatives if column in out.columns), None)
        if source is not None:
            values = _finite(out[source])
        elif name == "pre_share_profesional_directivo" and {
            "pre_personal_profesional", "pre_personal_directivos"
        }.issubset(out.columns):
            # El denominador valido es pre_personal_total. Nunca usar
            # planilla_homogeneo: directivos + profesional puede superarla.
            professional = _finite(out["pre_personal_profesional"])
            directors = _finite(out["pre_personal_directivos"])
            combined = professional + directors
            source = "pre_personal_profesional + pre_personal_directivos"
            if "pre_personal_total" in out.columns:
                total = _finite(out["pre_personal_total"]).where(lambda value: value > 0)
                values = combined.div(total)
                source = f"({source}) / pre_personal_total"
            else:
                # Only sum components without a denominator if the source
                # explicitly supplies proportions rather than headcounts.
                share_alternatives = (
                    "pre_share_profesional",
                    "pre_share_directivos",
                    "pre_share_directivo",
                    "pre_profesional_share",
                    "pre_directivos_share",
                )
                professional_share = next(
                    (column for column in share_alternatives if "profesional" in column and column in out.columns),
                    None,
                )
                director_share = next(
                    (column for column in share_alternatives if "directiv" in column and column in out.columns),
                    None,
                )
                if professional_share and director_share:
                    values = _finite(out[professional_share]) + _finite(out[director_share])
                    source = f"{professional_share} + {director_share}"
                else:
                    rows.append(
                        {
                            "capacity_measure": name,
                            "status": "NO_DISPONIBLE",
                            "source": source,
                            "error": "Falta pre_personal_total para calcular share profesional/directivo",
                        }
                    )
                    continue
            values = values.where(values.between(0, 1))
        else:
            rows.append(
                {
                    "capacity_measure": name,
                    "status": "NO_DISPONIBLE",
                    "source": "",
                    "error": "No existe la variable pre-eleccion ni componentes para derivarla",
                }
            )
            continue
        split_column = f"capacity_{name}"
        out[split_column] = pd.Series(pd.NA, index=out.index, dtype="string")
        medians = values.groupby(out["anio_eleccion"]).median()
        for election, median in medians.items():
            selected = out["anio_eleccion"].eq(election) & values.notna()
            out.loc[selected, split_column] = np.where(
                values.loc[selected] >= median, "high", "low"
            )
            rows.append(
                {
                    "capacity_measure": name,
                    "source": source,
                    "anio_eleccion": int(election),
                    "median": float(median),
                    "n_nonmissing": int(selected.sum()),
                    "status": "OK",
                    "error": "",
                }
            )
    return out, pd.DataFrame(rows)


def run_mechanisms(
    mandate: pd.DataFrame,
    outcomes: Iterable[str],
    band: float | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Election and pre-treatment administrative-capacity heterogeneity."""
    rows: list[dict[str, object]] = []
    available = [outcome for outcome in outcomes if outcome in mandate.columns]
    for election in (2014, 2018):
        for outcome in available:
            selected = outcome_sample(mandate, outcome, election=election)
            rows.append(
                run_rdd_estimate(
                    selected,
                    outcome,
                    bandwidth=band,
                    mechanism="election",
                    split=str(election),
                    sample="mandate_mean",
                )
            )
    enriched, thresholds = add_capacity_splits(mandate)
    split_columns = [column for column in enriched.columns if column.startswith("capacity_pre_")]
    for split_column in split_columns:
        measure = split_column.removeprefix("capacity_")
        for split in ("low", "high"):
            for outcome in available:
                selected = outcome_sample(
                    enriched.loc[enriched[split_column].eq(split)], outcome
                )
                rows.append(
                    run_rdd_estimate(
                        selected,
                        outcome,
                        cluster="ubigeo_inei",
                        bandwidth=band,
                        mechanism=measure,
                        split=split,
                        sample="mandate_mean",
                    )
                )
    return pd.DataFrame(rows), thresholds


def run_robustness(
    mandate: pd.DataFrame,
    term: pd.DataFrame,
    outcomes: Iterable[str],
) -> pd.DataFrame:
    """Bandwidth/polynomial/mismatch/placebo/2022-exclusion sensitivity grid.

    ``exclude_2022_p1`` recomputes each mandate mean without calendar 2022, for
    both MEF and RENAMU outcomes. For RENAMU it explicitly compares 2015--2021
    with the main 2015--2022 estimates because of 2022 non-response; for MEF it
    is only a temporal sensitivity and never selects rows by RENAMU availability.
    Locacion de servicios remains restricted to its comparable 2015--2018 window.
    MSE bandwidths are selected separately for each outcome and estimand. A
    placebo cutoff uses its own MSE selector. No effect at +/-0.03 is implied by
    construction; these are empirical falsification estimates, not forced zeros.
    """
    rows: list[dict[str, object]] = []
    for outcome in outcomes:
        if outcome not in mandate.columns:
            continue
        if outcome == "personal_locacion_servicios":
            mean_sample = outcome_sample(mandate, outcome, election=2014)
        else:
            mean_sample = outcome_sample(mandate, outcome)
        reference = mse_bandwidth(mean_sample, outcome, cluster="ubigeo_inei")
        base_result = run_rdd_estimate(
            mean_sample, outcome, cluster="ubigeo_inei", robustness="h_mse_p1"
        )
        base_result["reference_h_mse"] = reference
        rows.append(base_result)
        for label, factor in (("0.5_h_mse_p1", 0.5), ("1.5_h_mse_p1", 1.5)):
            result = (
                run_rdd_estimate(
                    mean_sample,
                    outcome,
                    cluster="ubigeo_inei",
                    bandwidth=factor * reference,
                    robustness=label,
                    reference_h_mse=reference,
                )
                if np.isfinite(reference)
                else {
                    "outcome": outcome,
                    "robustness": label,
                    "reference_h_mse": reference,
                    "status": "ERROR",
                    "error": "No se pudo seleccionar h_MSE base",
                }
            )
            rows.append(result)
        rows.append(
            run_rdd_estimate(
                mean_sample,
                outcome,
                cluster="ubigeo_inei",
                bandwidth=0.05,
                robustness="fixed_0.05_p1",
                reference_h_mse=reference,
            )
        )
        rows.append(
            run_rdd_estimate(
                mean_sample,
                outcome,
                cluster="ubigeo_inei",
                p=2,
                robustness="h_mse_p2",
                reference_h_mse=reference,
            )
        )
        clean = filter_onpe_jne(mean_sample, exclude_mismatch=True)
        rows.append(
            run_rdd_estimate(
                clean,
                outcome,
                cluster="ubigeo_inei",
                robustness="exclude_mismatch_p1",
                reference_h_mse=reference,
            )
        )
        for cutoff in (-0.03, 0.03):
            rows.append(
                run_rdd_estimate(
                    mean_sample,
                    outcome,
                    cluster="ubigeo_inei",
                    cutoff=cutoff,
                    robustness=f"placebo_{cutoff:+.2f}_p1",
                    reference_h_mse=reference,
                )
            )
        no2022_column = f"_no2022_{outcome}"
        if no2022_column in mean_sample.columns:
            selected = outcome_sample(mean_sample, outcome, exclude_2022=True)
            rows.append(
                run_rdd_estimate(
                    selected,
                    outcome,
                    cluster="ubigeo_inei",
                    robustness="exclude_2022_p1",
                    sample="mandate_mean_no2022",
                    reference_h_mse=reference,
                )
            )
        else:
            rows.append(
                {
                    "outcome": outcome,
                    "robustness": "exclude_2022_p1",
                    "status": "NO_DISPONIBLE",
                    "error": "Falta anio para identificar 2022",
                }
            )
    return pd.DataFrame(rows)


def binned_rd_data(
    frame: pd.DataFrame,
    outcome: str,
    score: str = "running_var",
    bandwidth: float | None = None,
    bins: int = 20,
    cutoff: float = 0.0,
) -> pd.DataFrame:
    """Return separate equal-width bins on each side, never straddling the cutoff."""
    _require_columns(frame, [outcome, score])
    work = frame[[outcome, score]].copy()
    work[outcome] = _finite(work[outcome])
    work[score] = _finite(work[score])
    work = work.dropna()
    if bandwidth is not None:
        work = work.loc[(work[score] - cutoff).abs() <= bandwidth]
    rows = []
    for side, selected in (("left", work.loc[work[score] < cutoff]), ("right", work.loc[work[score] >= cutoff])):
        if selected.empty:
            continue
        n_bins = min(int(bins), selected[score].nunique())
        if n_bins < 1:
            continue
        try:
            bin_id = pd.cut(selected[score], bins=n_bins, duplicates="drop")
            grouped = selected.groupby(bin_id, observed=True)
            for interval, values in grouped:
                rows.append(
                    {
                        "outcome": outcome,
                        "side": side,
                        "running_var": values[score].mean(),
                        "outcome_mean": values[outcome].mean(),
                        "n": len(values),
                        "bin_left": float(interval.left),
                        "bin_right": float(interval.right),
                    }
                )
        except (TypeError, ValueError):
            continue
    return pd.DataFrame(rows)


def _figure_title(title: str, mode: str) -> str:
    return f"{PILOT_LABEL} | {title}" if mode == "incumbent_party" else title


def _save_figure(figure: plt.Figure, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(figure)


def plot_binned_rd(
    frame: pd.DataFrame,
    outcome: str,
    path: Path,
    mode: str = "incumbent_party",
    bandwidth: float | None = None,
) -> None:
    """Binned RD means plus local linear fits on each side of zero."""
    _require_columns(frame, [outcome, "running_var"])
    binned = binned_rd_data(frame, outcome, bandwidth=bandwidth)
    fig, ax = plt.subplots(figsize=(7.5, 5.0))
    if not binned.empty:
        for side, color in (("left", "#2b6cb0"), ("right", "#c53030")):
            selected = binned.loc[binned["side"].eq(side)]
            if selected.empty:
                continue
            ax.scatter(
                selected["running_var"],
                selected["outcome_mean"],
                s=22 + 30 * selected["n"] / selected["n"].max(),
                color=color,
                alpha=0.75,
                label=f"{side} (n={int(selected['n'].sum())})",
            )
            if len(selected) >= 2:
                ax.plot(selected["running_var"], selected["outcome_mean"], color=color, linewidth=1.2)
    ax.axvline(0.0, color="black", linestyle="--", linewidth=1.0)
    ax.set(xlabel="Running variable (signed margin)", ylabel=outcome)
    ax.set_title(_figure_title(f"Binned RD: {outcome}", mode))
    if mode == "incumbent_party":
        fig.text(0.5, 0.01, PILOT_NOTE, ha="center", fontsize=9)
    ax.legend(frameon=False)
    ax.grid(alpha=0.15)
    _save_figure(fig, path)


def plot_density(
    elections: pd.DataFrame,
    path: Path,
    mode: str = "incumbent_party",
) -> None:
    """Observed score histograms, pooled and by election, with mismatch sensitivity."""
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2), sharey=False)
    subsets = [
        ("2014", elections.loc[elections["anio_eleccion"].eq(2014)]),
        ("2018", elections.loc[elections["anio_eleccion"].eq(2018)]),
        ("pooled", elections),
    ]
    for ax, (label, selected) in zip(axes, subsets):
        for excluded, linestyle in ((False, "-"), (True, "--")):
            filtered = filter_onpe_jne(selected, exclude_mismatch=excluded)
            values = _finite(filtered["running_var"]).dropna().to_numpy()
            if not len(values):
                continue
            ax.hist(
                values,
                bins=min(30, max(5, values.size // 10)),
                density=True,
                histtype="step",
                linestyle=linestyle,
                linewidth=1.4,
                label="sin mismatch" if excluded else "todos",
            )
        ax.axvline(0.0, color="black", linestyle=":", linewidth=0.8)
        ax.set_title(label)
        ax.set_xlabel("Running variable")
    axes[0].set_ylabel("Densidad")
    axes[-1].legend(frameon=False, fontsize=8)
    fig.suptitle(_figure_title("Densidad de la running variable", mode))
    if mode == "incumbent_party":
        fig.text(0.5, 0.005, PILOT_NOTE, ha="center", fontsize=9)
    fig.tight_layout()
    _save_figure(fig, path)


def plot_term_dynamics(
    estimates: pd.DataFrame,
    outcome: str,
    path: Path,
    mode: str = "incumbent_party",
) -> None:
    """RD estimates for term years 1--4 with robust 95% confidence intervals."""
    selected = estimates.loc[
        estimates["outcome"].eq(outcome) & estimates["status"].eq("OK")
    ].copy()
    fig, ax = plt.subplots(figsize=(7.0, 4.8))
    if not selected.empty:
        years = pd.to_numeric(selected["term_year"], errors="coerce")
        effects = pd.to_numeric(selected["estimate"], errors="coerce")
        se = pd.to_numeric(selected["se_robust"], errors="coerce")
        ax.errorbar(
            years,
            effects,
            yerr=1.96 * se,
            fmt="o-",
            capsize=4,
            color="#2b6cb0",
        )
        for year, effect in zip(years, effects):
            ax.annotate(f"{effect:.3g}", (year, effect), xytext=(0, 8), textcoords="offset points", ha="center", fontsize=8)
    ax.axhline(0.0, color="black", linestyle="--", linewidth=1.0)
    ax.set_xticks(list(TERM_YEARS))
    ax.set_xlabel("Anio del mandato (term_year)")
    ax.set_ylabel("Efecto RD (IC robusto 95%)")
    ax.set_title(_figure_title(f"Dinamica: {outcome}", mode))
    if mode == "incumbent_party":
        fig.text(0.5, 0.01, PILOT_NOTE, ha="center", fontsize=9)
    ax.grid(alpha=0.15)
    _save_figure(fig, path)


def _tag_table(table: pd.DataFrame, mode: str) -> pd.DataFrame:
    out = table.copy()
    out["mode"] = mode
    out["report_label"] = PILOT_LABEL if mode == "incumbent_party" else mode
    remaining = [column for column in out.columns if column not in ("mode", "report_label")]
    return out[["mode", "report_label", *remaining]]


def _write_block(
    table: pd.DataFrame,
    name: str,
    directory: Path,
    mode: str,
    title: str | None = None,
    markdown_columns: list[str] | None = None,
) -> None:
    """CSV and a dependency-free Markdown rendering for each report block."""
    tagged = _tag_table(table, mode)
    tagged.to_csv(directory / f"{name}.csv", index=False)
    display = tagged.copy()
    if markdown_columns is not None:
        ordered = [c for c in markdown_columns if c in display.columns]
        ordered += [c for c in display.columns if c not in ordered]
        display = display[ordered]
    for column in display.select_dtypes(include=["float"]).columns:
        display[column] = display[column].map(
            lambda value: f"{value:.6g}" if np.isfinite(value) else ""
        )
    display = display.astype(object).where(display.notna(), "")
    lines = [f"# {_figure_title(title or name.replace('_', ' '), mode)}", ""]
    if mode == "incumbent_party":
        lines.extend([f"**{PILOT_NOTE}**", ""])
    if display.empty:
        lines.extend(["Sin estimaciones disponibles para este bloque.", ""])
    else:
        columns = [str(column) for column in display.columns]
        lines.append("| " + " | ".join(columns) + " |")
        lines.append("| " + " | ".join(["---"] * len(columns)) + " |")
        for row in display.itertuples(index=False, name=None):
            values = [str(value).replace("|", "\\|").replace("\n", " ") for value in row]
            lines.append("| " + " | ".join(values) + " |")
        lines.append("")
    (directory / f"{name}.md").write_text("\n".join(lines), encoding="utf-8")


def run_analysis(
    elections: pd.DataFrame,
    panel: pd.DataFrame,
    pre: pd.DataFrame | None = None,
    mode: str = "incumbent_party",
    band: float | None = None,
    reports_root: Path = REPORTS,
) -> dict[str, pd.DataFrame]:
    """Run and write all blocks for a prepared signed-score election frame."""
    if band is not None and (not np.isfinite(band) or band <= 0):
        raise ValueError("--band debe ser positivo y finito")
    if mode not in MODES or mode == "national_vs_regional":
        raise ValueError(f"Modo no ejecutable por run_analysis: {mode}")
    _require_columns(elections, ["ubigeo_inei", "anio_eleccion", "running_var"])
    if "onpe_jne_status" not in elections.columns:
        elections = elections.copy()
        elections["onpe_jne_status"] = "not_available"
        warnings.warn("Falta onpe_jne_status; exclusion mismatch queda sin efecto", stacklevel=2)
    tables_dir = Path(reports_root) / "tables_2015_2022" / mode
    figures_dir = Path(reports_root) / "figures_2015_2022" / mode
    tables_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)
    availability = outcome_availability(panel.columns, mode)
    missing = availability.loc[availability["status"].eq("NO_DISPONIBLE"), "outcome"].tolist()
    if missing:
        warnings.warn(
            f"[{mode}] outcomes omitidos por columnas ausentes: {', '.join(missing)}",
            stacklevel=2,
        )
        print(f"[{mode}] NO_DISPONIBLE outcomes: {', '.join(missing)}")
    mandate, term = assemble_analysis_data(elections, panel, pre)
    density, balance = run_validity(elections, pre, panel)
    main_mandate, main_term = run_outcome_models(mandate, term, band=band)
    mechanisms, thresholds = run_mechanisms(
        mandate, availability.loc[availability["status"].eq("DISPONIBLE"), "outcome"], band=band
    )
    robustness = run_robustness(
        mandate, term, availability.loc[availability["status"].eq("DISPONIBLE"), "outcome"]
    )
    blocks = {
        "availability": availability,
        "validity_density": density,
        "validity_covariate_balance": balance,
        "main_mandate_mean": main_mandate,
        "main_term_year": main_term,
        "mechanisms": mechanisms,
        "capacity_thresholds": thresholds,
        "robustness": robustness,
    }
    for name, table in blocks.items():
        if name == "validity_covariate_balance":
            _write_block(
                table,
                name,
                tables_dir,
                mode,
                markdown_columns=[
                    "election",
                    "outcome",
                    "measure",
                    "estimate",
                    "se_robust",
                    "p_value_robust",
                    "bandwidth",
                    "n",
                    "n_effective_left",
                    "n_effective_right",
                    "n_effective_total",
                    "status",
                ],
            )
        else:
            _write_block(table, name, tables_dir, mode)
    plot_density(elections, figures_dir / "density.png", mode)
    if not main_mandate.empty and "status" in main_mandate:
        for row in main_mandate.loc[main_mandate["status"].eq("OK")].itertuples():
            outcome = str(row.outcome)
            plot_sample = outcome_sample(
                mandate,
                outcome,
                election=2014 if outcome == "personal_locacion_servicios" else None,
            )
            plot_binned_rd(
                plot_sample,
                outcome,
                figures_dir / f"binned_rd_{outcome}.png",
                mode,
                bandwidth=float(row.bandwidth),
            )
    if not main_term.empty and "status" in main_term:
        successful = main_term.loc[main_term["status"].eq("OK"), "outcome"].unique()
        for outcome in successful:
            plot_term_dynamics(
                main_term,
                str(outcome),
                figures_dir / f"dynamics_{outcome}.png",
                mode,
            )
    return blocks


def load_inputs(
    onpe_path: Path | None = None,
    panel_path: Path | None = None,
    pre_path: Path | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame | None]:
    """Read the three documented inputs; missing optional pre-data only warns."""
    onpe_path = onpe_path or INTERIM / "onpe_district_margins.parquet"
    panel_path = panel_path or PROCESSED / "master_panel.parquet"
    pre_path = pre_path or INTERIM / "rdd_pre_treatment_covariates.parquet"
    if not onpe_path.is_file():
        raise FileNotFoundError(f"Falta insumo obligatorio: {onpe_path}")
    if not panel_path.is_file():
        raise FileNotFoundError(f"Falta insumo obligatorio: {panel_path}")
    onpe = pd.read_parquet(onpe_path)
    panel = pd.read_parquet(panel_path)
    if pre_path.is_file():
        pre = pd.read_parquet(pre_path)
    else:
        pre = None
        warnings.warn(
            f"NO_DISPONIBLE: {pre_path}; balance y splits pre-eleccion se omiten",
            stacklevel=2,
        )
    return onpe, panel, pre


def run_mode_incumbent_pilot(
    onpe: pd.DataFrame | None = None,
    panel: pd.DataFrame | None = None,
    pre: pd.DataFrame | None = None,
    band: float | None = None,
    reports_root: Path = REPORTS,
) -> int:
    """Executable party-continuity pilot. Every output is labelled as a stress test."""
    supplied_pre = pre
    if onpe is None or panel is None:
        loaded_onpe, loaded_panel, loaded_pre = load_inputs()
        onpe = loaded_onpe if onpe is None else onpe
        panel = loaded_panel if panel is None else panel
        pre = supplied_pre if supplied_pre is not None else loaded_pre
    elections = build_incumbent_running_var(onpe)
    print(f"[{PILOT_LABEL}] {PILOT_NOTE}")
    print(
        "Elecciones utilizables: "
        f"{int(elections['running_var'].notna().sum())}/{len(elections)}; "
        "NaN = partido ganador previo fuera del top 2 o margen faltante."
    )
    run_analysis(elections, panel, pre, "incumbent_party", band, reports_root)
    return 0


def build_experience_binary_running_var(onpe: pd.DataFrame) -> pd.DataFrame:
    """Experience contrast restricted to binary 0/1 indicators of prior experience."""
    out = build_experience_running_var(onpe)
    observed = pd.concat(
        [pd.to_numeric(out["exp_winner"], errors="coerce"), pd.to_numeric(out["exp_runnerup"], errors="coerce")]
    ).dropna()
    if not observed.isin((0, 1)).all():
        raise ValueError(
            "experience_binary requiere exp_winner/exp_runnerup binarios 0/1; "
            "use experience_continuous para anios de experiencia"
        )
    return out


def run_mode_experience(
    mode: str,
    onpe: pd.DataFrame | None = None,
    panel: pd.DataFrame | None = None,
    pre: pd.DataFrame | None = None,
    band: float | None = None,
    reports_root: Path = REPORTS,
) -> int:
    """Run an experience mode once JNE CVs populate the ONPE input."""
    if mode not in ("experience_binary", "experience_continuous"):
        raise ValueError(f"Modo de experiencia invalido: {mode}")
    supplied_pre = pre
    if onpe is None or panel is None:
        loaded_onpe, loaded_panel, loaded_pre = load_inputs()
        onpe = loaded_onpe if onpe is None else onpe
        panel = loaded_panel if panel is None else panel
        pre = supplied_pre if supplied_pre is not None else loaded_pre
    builder = build_experience_binary_running_var if mode == "experience_binary" else build_experience_running_var
    elections = builder(onpe)
    run_analysis(elections, panel, pre, mode, band, reports_root)
    return 0


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=MODES)
    parser.add_argument(
        "--band",
        type=float,
        default=None,
        help="Ancho fijo positivo para estimaciones principales/mecanismos (por defecto h_MSE por outcome)",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    if args.band is not None and (not np.isfinite(args.band) or args.band <= 0):
        print("ERROR: --band debe ser positivo y finito", file=sys.stderr)
        return 2
    if args.mode == "national_vs_regional":
        print("NO_DISPONIBLE: TIPO_AGRUPACION no persistida en onpe_district_margins.parquet")
        return 2
    try:
        if args.mode == "incumbent_party":
            return run_mode_incumbent_pilot(band=args.band)
        return run_mode_experience(args.mode, band=args.band)
    except ValueError as exc:
        # Expected unavailable-data conditions are explicit, not hidden tracebacks.
        print(str(exc), file=sys.stderr)
        return 2
    except (FileNotFoundError, ImportError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
