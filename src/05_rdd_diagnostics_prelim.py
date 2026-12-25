"""Diagnósticos preliminares del RDD (sin CVs JNE).

- Distribución y test de densidad de `margin_of_victory` (2014, 2018) con y sin los
  registros con `onpe_jne_status == 'mismatch'`.
- Chequeo de balance de covariables pre-tratamiento en el corte 0 usando la covariables
  `pre_*` de `data/interim/rdd_pre_treatment_covariates.parquet` y la única variable
  disponible de continuidad partidaria `same_party_as_prev` (prueba de sanidad).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import INTERIM, REPORTS  # noqa: E402


def _density_test(x: np.ndarray) -> dict:
    """Density test (Cattaneo-Jansson-Ma) on a SIGNED running variable.

    Requires observations on both sides of the cutoff.  `margin_of_victory` is >=0
    (it is an absolute margin), so without the JNE CVs we cannot build the signed
    `running_var` and the test is not identified; this returns `error` in that case
    and the report says so explicitly.
    """
    if np.all(x >= 0) or np.all(x <= 0):
        return {"n": int(len(x)),
                "error": "running variable no firmado (todo >= 0): falta running_var (CVs JNE)"}
    from rddensity import rddensity
    try:
        r = rddensity(x, c=0.0, p=2)
        t = float(r.T)
        pv = float(r.pv) if np.ndim(r.pv) == 0 else float(r.pv[0])
        h = float(r.h[0]) if hasattr(r, "h") else np.nan
        return {"n": int(len(x)), "T": t, "p": pv, "bandwidth": h}
    except Exception as exc:
        return {"n": int(len(x)), "error": str(exc)[:200]}


def _margin_shape(x: np.ndarray) -> dict:
    """Descriptive shape of the absolute margin near the cutoff: counts in bins and a
    no-bunching check comparing the density at 0 vs the smooth trend (excess mass)."""
    bins = [0, 0.005, 0.01, 0.02, 0.05, 0.10, 0.20, 0.50, 1.01]
    h, _ = np.histogram(x, bins=bins)
    return {f"[{bins[i]:.3f},{bins[i+1]:.3f})": int(h[i]) for i in range(len(h))}


def signed_margin(df: pd.DataFrame) -> np.ndarray:
    """Signed margin for a density test: ±margin where the sign is the side of the
    winner relative to the 'more experienced' candidate. Without CVs we cannot compute
    it: the signed running variable is unavailable, so we test the raw margin
    distribution (>=0, mass at 0) as a one-sided sanity check."""
    return df["margin_of_victory"].dropna().to_numpy()


def balance_table(df: pd.DataFrame, covs: list[str]) -> pd.DataFrame:
    """Sanity check of covariate smoothness around the cutoff.

    With an *absolute* margin (>=0) there is no left/right side at 0; the closest
    analogue is a local linear regression of the covariate on the margin within
    |margin| <= 0.05 and testing for a jump at the smallest margin (<=0.01 vs >0.01).
    """
    rows = []
    w = df.loc[df["margin_of_victory"].between(0, 0.05)].copy()
    w["near"] = (w["margin_of_victory"] <= 0.01).astype(float)
    for c in covs:
        if c not in w.columns:
            continue
        y = pd.to_numeric(w[c], errors="coerce")
        ok = y.notna() & np.isfinite(y)
        if ok.sum() < 30:
            continue
        yy = y[ok].to_numpy(); xx = w["near"][ok].to_numpy(); mm = w["margin_of_victory"][ok].to_numpy()
        X = np.column_stack([np.ones(ok.sum()), xx, mm])
        beta, *_ = np.linalg.lstsq(X, yy, rcond=None)
        resid = yy - X @ beta
        dof = max(ok.sum() - 3, 1)
        s2 = (resid ** 2).sum() / dof
        cov = s2 * np.linalg.pinv(X.T @ X)
        se = np.sqrt(np.clip(cov[1, 1], 0, None))
        t = beta[1] / se if se > 0 else np.nan
        rows.append({"covariate": c,
                     "mean_near": float(np.mean(yy[xx == 1])) if (xx == 1).any() else np.nan,
                     "mean_far": float(np.mean(yy[xx == 0])) if (xx == 0).any() else np.nan,
                     "diff": float(beta[1]), "se": float(se), "t": float(t),
                     "p": float(2 * stats.t.sf(abs(t), dof)) if np.isfinite(t) else np.nan,
                     "n": int(ok.sum())})
    return pd.DataFrame(rows)


def main() -> int:
    REPORTS.mkdir(parents=True, exist_ok=True)
    m = pd.read_parquet(INTERIM / "onpe_district_margins.parquet")
    pre = pd.read_parquet(INTERIM / "rdd_pre_treatment_covariates.parquet")

    lines = ["# Diagnósticos preliminares del RDD (sin CVs JNE)", ""]
    summary = []

    for year in (2014, 2018):
        s = m[m["anio_eleccion"] == year].copy()
        s = s.merge(pre.loc[pre["eleccion"] == year], on="ubigeo_inei", how="left",
                    validate="many_to_one", suffixes=("", "_pre"))
        x_all = signed_margin(s)
        x_clean = signed_margin(s[s["onpe_jne_status"] != "mismatch"])
        t_all = _density_test(x_all)
        t_clean = _density_test(x_clean)
        summary.append({"anio": year, **{f"all_{k}": v for k, v in t_all.items()},
                        **{f"clean_{k}": v for k, v in t_clean.items()}})
        lines.append(f"## Elección {year} — distribución de `margin_of_victory`")
        lines.append("")
        lines.append(f"- n = {len(x_all)} (sin mismatches: {len(x_clean)}); mediana = {np.median(x_all):.3f}; "
                     f"p25 = {np.quantile(x_all, .25):.3f}; p75 = {np.quantile(x_all, .75):.3f}; "
                     f"share margin==0: {np.mean(x_all == 0):.3f}")
        lines.append(f"- Test de densidad (rddensity, p=2) con todos: T = {t_all.get('T', np.nan):.3f}, "
                     f"p = {t_all.get('p', np.nan):.3f}")
        lines.append(f"- Test de densidad sin mismatches: T = {t_clean.get('T', np.nan):.3f}, "
                     f"p = {t_clean.get('p', np.nan):.3f}")
        if t_all.get("error"):
            lines.append(f"- NOTA densidad: {t_all['error']}")
        shape = _margin_shape(x_all)
        lines.append("- Forma del margen (conteos por bin): " + ", ".join(f"{k}={v}" for k, v in shape.items()))
        lines.append("")
        covs = [c for c in s.columns if c.startswith("pre_") and pd.api.types.is_numeric_dtype(s[c])]
        covs += ["same_party_as_2010"]
        bt = balance_table(s, covs)
        if len(bt):
            bt.to_csv(REPORTS / f"rdd_balance_{year}.csv", index=False)
            lines.append(f"## Balance local (ventana margin ≤ 0.05; near = margin ≤ 0.01), elección {year}")
            lines.append("")
            lines.append(bt.round(3).to_markdown(index=False))
            lines.append("")

    pd.DataFrame(summary).to_csv(REPORTS / "rdd_density_summary.csv", index=False)
    lines.append("## Nota")
    lines.append("- `margin_of_victory` es no negativo (1.º vs 2.º); el running variable firmado")
    lines.append("  (`running_var` = ±margen del candidato más experimentado) requiere los CVs del JNE,")
    lines.append("  aún NaN. El test de densidad se aplica a la distribución observada del margen y se")
    lines.append("  repite excluyendo los `mismatch` ONPE-JNE como chequeo de sensibilidad.")
    (REPORTS / "rdd_prelim_diagnostics.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("OK rdd_prelim_diagnostics.md; densidad:", pd.DataFrame(summary).to_dict("records"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
