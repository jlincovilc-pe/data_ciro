"""Fase 0 — Auditoría de la base Excel y normalización de nombres / clave dist_id.

Ubigeo: si data/raw/ubigeo/ubigeo_catalogo.{csv,xlsx} existe, se agrega la columna
UBIGEO a partir del catálogo oficial; si no existe, UBIGEO queda como NaN y la clave
compuesta normalizada (depto|prov|dist) es la única llave territorial. No se inventan
códigos.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    BASE_XLSX, DEPT_COL, INTERIM, PROV_COL, RAW, REPORTS, ROOT,
    load_base, load_ubigeo_catalog, norm_key, norm_text,
)

OVERRIDES_PATH = ROOT / "config" / "ubigeo_manual_overrides.csv"


def load_overrides() -> dict[str, str]:
    """Explicit, versioned UBIGEO overrides for raw key triples the workbook spells
    differently from INEI.  This is a documented crosswalk, not hidden hardcode."""
    if not OVERRIDES_PATH.is_file():
        return {}
    df = pd.read_csv(OVERRIDES_PATH, dtype=str)
    return {str(k).strip(): str(v).strip().zfill(6) for k, v in zip(df["raw_key"], df["ubigeo_inei"])}

DIST_COL = "DISTRITOS"
EXPECTED_ROWS = 13136
EXPECTED_DISTRICTS = 1642


def normalize_base(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    out["depto_norm"] = out[DEPT_COL].map(norm_key)
    out["prov_norm"] = out[PROV_COL].map(norm_key)
    out["dist_norm"] = out[DIST_COL].map(norm_key)
    out["dist_id"] = out["depto_norm"] + "|" + out["prov_norm"] + "|" + out["dist_norm"]
    out["Años"] = pd.to_numeric(out["Años"], errors="coerce").astype("Int64")
    return out


def attach_ubigeo(frame: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    catalog = load_ubigeo_catalog()
    report: dict = {"catalog_found": catalog is not None}
    if catalog is None:
        frame["UBIGEO"] = pd.NA
        report.update({"matched": 0, "unmatched_districts": 0, "status": "PENDIENTE_CATALOGO_UBIGEO"})
        return frame, report

    keys = frame[["depto_norm", "prov_norm", "dist_norm"]].drop_duplicates()
    merged = keys.merge(
        catalog,
        left_on=["depto_norm", "prov_norm", "dist_norm"],
        right_on=["DEPARTAMENTO", "PROVINCIA", "DISTRITO"],
        how="left",
    )
    collisions = merged["UBIGEO"].notna().groupby(
        merged[["depto_norm", "prov_norm", "dist_norm"]].agg("|".join, axis=1)
    ).nunique()
    collision_ids = collisions[collisions > 1].index.tolist()
    # Same-name districts in different provinces are expected; a name collision
    # (same triple -> >1 UBIGEO) is a hard error because it makes the join ambiguous.
    if collision_ids:
        raise AssertionError(f"Colisiones UBIGEO para la misma clave: {collision_ids[:10]}")

    frame = frame.merge(
        merged.drop(columns=["DEPARTAMENTO", "PROVINCIA", "DISTRITO"]),
        on=["depto_norm", "prov_norm", "dist_norm"], how="left",
    )
    unmatched = merged.loc[merged["UBIGEO"].isna(), ["depto_norm", "prov_norm", "dist_norm"]].copy()

    # Explicit, versioned overrides (config/ubigeo_manual_overrides.csv).
    overrides = load_overrides()
    override_applied = 0
    if overrides and len(unmatched):
        keys_idx = unmatched["depto_norm"] + "|" + unmatched["prov_norm"] + "|" + unmatched["dist_norm"]
        hit = keys_idx.map(overrides)
        if hit.notna().any():
            override_applied = int(hit.notna().sum())
            key_frame = frame["depto_norm"] + "|" + frame["prov_norm"] + "|" + frame["dist_norm"]
            frame.loc[frame["UBIGEO"].isna(), "UBIGEO"] = key_frame.map(overrides)
            unmatched = unmatched.loc[
                ~(unmatched["depto_norm"] + "|" + unmatched["prov_norm"] + "|" + unmatched["dist_norm"]).isin(overrides)
            ].reset_index(drop=True)
        report["overrides_applied"] = override_applied

    # Third attempt: same department + same district name (hyphenated names and
    # province typos in the workbook). Only used when the match is unambiguous.
    if len(unmatched):
        cat2 = catalog.copy()
        cat2["dist_key"] = cat2["DISTRITO"].str.replace("-", " ", regex=False)
        left = unmatched.assign(dist_key=unmatched["dist_norm"])
        cand = left.merge(
            cat2, left_on=["depto_norm", "dist_key"], right_on=["DEPARTAMENTO", "dist_key"],
            how="left", suffixes=("", "_cat"),
        )
        per_key = cand.groupby(["depto_norm", "prov_norm", "dist_norm"])["UBIGEO"].nunique()
        ok = per_key[per_key == 1].index
        resolved = cand.set_index(["depto_norm", "prov_norm", "dist_norm"]).loc[
            cand.set_index(["depto_norm", "prov_norm", "dist_norm"]).index.isin(ok)
        ].reset_index()
        cols = [c for c in ("depto_norm", "prov_norm", "dist_norm", "UBIGEO", "PROVINCIA", "DISTRITO_cat") if c in resolved.columns]
        resolved = resolved[cols].copy()
        resolved["method"] = "dept+dist_name_unique"
        # fill the frame
        lookup = resolved.set_index(["depto_norm", "prov_norm", "dist_norm"])["UBIGEO"]
        mask = frame["UBIGEO"].isna()
        frame.loc[mask, "UBIGEO"] = frame.loc[mask].set_index(
            ["depto_norm", "prov_norm", "dist_norm"]).index.map(lookup).astype(object)
        still = unmatched.merge(
            resolved[["depto_norm", "prov_norm", "dist_norm"]].assign(found=True),
            on=["depto_norm", "prov_norm", "dist_norm"], how="left",
        )
        unmatched = still[still["found"].isna()][["depto_norm", "prov_norm", "dist_norm"]]
        report["resolved_by_name_fallback"] = int(len(resolved))
        report["fallback_examples"] = resolved.head(25).astype(str).to_dict("records")

    # Export the fallback audit (records resolved by name fallback, for human review).
    if "fallback_examples" in report:
        fe = pd.DataFrame(report["fallback_examples"])
        if "UBIGEO" in fe.columns:
            fe["UBIGEO"] = fe["UBIGEO"].astype(str).str.zfill(6)
        fe.to_csv(REPORTS / "ubigeo_fallback_audit.csv", index=False)
    else:
        pd.DataFrame(columns=["depto_norm", "prov_norm", "dist_norm", "UBIGEO", "PROVINCIA", "method"]).to_csv(
            REPORTS / "ubigeo_fallback_audit.csv", index=False
        )
    # Manual-review list for the remaining unmatched keys: no code is invented.
    # Attach the closest catalogue candidates (same district name, any dept/prov)
    # so a human can decide; the candidate is NOT written into UBIGEO.
    manual = unmatched.copy()
    cand_rows = []
    for row in manual.itertuples(index=False):
        dist_key = row.dist_norm.replace("-", " ")
        cands = catalog.loc[catalog["DISTRITO"].str.replace("-", " ", regex=False).eq(dist_key)]
        cand_rows.append("; ".join(
            f"{r.UBIGEO} {r.DEPARTAMENTO}|{r.PROVINCIA}|{r.DISTRITO}" for r in cands.itertuples(index=False)
        ) or "sin candidato con ese nombre en el catalogo derivado")
    manual["closest_candidates"] = cand_rows
    manual["reason"] = ("sin coincidencia exacta de depto+prov+dist (probable error de nombre/provincia en el libro) "
                        "y sin coincidencia unica por depto+nombre; revisar candidatos, no se imputa codigo")
    manual.to_csv(REPORTS / "ubigeo_unmatched_manual_review.csv", index=False)
    n_override = int(report.get("overrides_applied", 0))
    n_fallback = int(report.get("resolved_by_name_fallback", 0))
    n_exact = int(len(keys) - len(unmatched) - n_override - n_fallback)
    report.update({
        "matched_districts": int(len(keys) - len(unmatched)),
        "matched_exact": n_exact,
        "resolved_by_name_fallback": n_fallback,
        "overrides_applied": n_override,
        "breakdown_sum": n_exact + n_fallback + n_override,
        "n_keys": int(len(keys)),
        "unmatched_districts": int(len(unmatched)),
        "unmatched_examples": unmatched.head(25).astype(str).to_dict("records"),
        "status": "OK" if len(unmatched) == 0 else "PARCIAL",
        "note": "matched_districts = matched_exact + resolved_by_name_fallback + overrides_applied",
    })
    return frame, report


def build_audit(frame: pd.DataFrame, ubigeo_report: dict) -> dict:
    years = sorted(int(y) for y in frame["Años"].dropna().unique())
    checks = {
        "n_rows": int(len(frame)),
        "n_districts": int(frame["dist_id"].nunique()),
        "n_years": len(years),
        "years": years,
        "duplicated_dist_year": int(frame.duplicated(["dist_id", "Años"]).sum()),
        "complete_balance": bool((frame.groupby("dist_id").size() == len(years)).all()),
        "missing": {k: int(v) for k, v in frame.isna().sum().items() if v > 0},
        "n_negative_A_EXFP": int((pd.to_numeric(frame["A_EXFP"], errors="coerce") < 0).sum()),
        "n_formula_cells": None,
        "ubigeo": ubigeo_report,
        "source": str(BASE_XLSX),
    }
    # Formula audit (read-only) over the workbook.
    try:
        xl = pd.ExcelFile(BASE_XLSX)
        wb = xl.book
        n_formula = 0
        for sheet in xl.sheet_names:
            ws = wb[sheet]
            for row in ws.iter_rows():
                for cell in row:
                    if isinstance(cell.value, str) and cell.value.startswith("="):
                        n_formula += 1
        checks["n_formula_cells"] = n_formula
    except Exception as exc:  # openpyxl optional detail only
        checks["formula_scan_error"] = str(exc)
    return checks


def main(write_report: bool = True) -> dict:
    INTERIM.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)
    frame = normalize_base(load_base())
    frame, ubigeo_report = attach_ubigeo(frame)
    frame.to_parquet(INTERIM / "panel_2015_2022_norm.parquet", index=False)
    frame.to_csv(INTERIM / "panel_2015_2022_norm.csv", index=False)
    audit = build_audit(frame, ubigeo_report)
    if write_report:
        (REPORTS / "audit_fase0.json").write_text(
            json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(json.dumps(audit["ubigeo"], ensure_ascii=False, indent=2))
    print(f"Fase 0 (parcial) OK: {audit['n_rows']} filas, {audit['n_districts']} distritos, {audit['n_years']} años")
    return audit


if __name__ == "__main__":
    main()
