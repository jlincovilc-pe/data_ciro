"""Fase 2 (parcial) — Márgenes electorales ONPE 2010/2014/2018 por UBIGEO.

Lee data/raw/onpe/erm{2010,2014,2018}_municipal_distrital.zip y calcula:
- votos_1ro, votos_2do, margin_of_victory (1ro-2do)/(1ro+2do), voto share
- running_var placeholder solo si hay CV de experiencia (no disponible: NaN)
- reelected: ganador 2014/2018 con el mismo partido que ganó 2010 en el mismo UBIGEO
  (proxy de reelección; el dato de persona no está en ONPE, se documenta en el codebook).

Reglas: se conservan las cuatro categorias NACIONAL/REGIONAL/PROVINCIAL/DISTRITAL
en municipal distrital; las actas anuladas no se cuentan. tipo_agrupacion_1ro/2do
conservan la categoria de los dos partidos con mas votos. Si un mismo partido tuviera
varias categorias dentro de un distrito, se usa la de mayor voto agregado y, en empate,
la primera en orden alfabetico (en los CSV 2010/2014/2018 no ocurre ningun caso).
Sin datos de CV del JNE la experiencia queda lista para enchufar por UBIGEO+partido.
"""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import INTERIM, RAW, REPORTS  # noqa: E402

ONPE = RAW / "onpe"
YEARS = (2010, 2014, 2018)
# All four agrupacion-registration types can field a list in the municipal-district
# election: national parties + regional/provincial/district movements. Filtering them
# out misidentifies the winner (verified against JNE autoridades electas: 99.4% party
# agreement with the winner from all types vs ~41% with NACIONAL+DISTRITAL only).
VALID_TIPOS = {"NACIONAL", "REGIONAL", "PROVINCIAL", "DISTRITAL"}


def load_year(year: int) -> pd.DataFrame:
    path = ONPE / f"erm{year}_municipal_distrital.zip"
    z = zipfile.ZipFile(path)
    name = [n for n in z.namelist() if n.lower().endswith(".csv")][0]
    with z.open(name) as fh:
        d = pd.read_csv(
            fh, sep=";", encoding="latin1", dtype=str,
            usecols=lambda c: c.upper() in {
                "UBIGEO", "DEPARTAMENTO", "PROVINCIA", "DISTRITO",
                "TIPO_AGRUPACION", "AGRUPACION_POLITICA", "VOTOS_OBTENIDOS",
                "ESTADO_MESA",
            },
            on_bad_lines="skip",
        )
    d.columns = [c.upper() for c in d.columns]
    d["UBIGEO"] = d["UBIGEO"].str.strip().str.zfill(6)
    # ONPE 2010 has a few split lines (party name in UBIGEO); keep only real 6-digit codes.
    d = d[d["UBIGEO"].str.fullmatch(r"\d{6}")]
    d = d[d["UBIGEO"] != "000000"]
    d["VOTOS"] = pd.to_numeric(d["VOTOS_OBTENIDOS"], errors="coerce").fillna(0)
    d["TIPO_AGRUPACION"] = d["TIPO_AGRUPACION"].str.strip().str.upper()
    d["AGRUPACION_POLITICA"] = d["AGRUPACION_POLITICA"].str.strip().str.upper()
    return d


def district_results(year: int) -> pd.DataFrame:
    d = load_year(year)
    d = d[d["TIPO_AGRUPACION"].isin(VALID_TIPOS)]
    d = d[~d["ESTADO_MESA"].str.upper().str.contains("ANULADA|NO INSTALADA", na=False)]
    g = (d.groupby(["UBIGEO", "AGRUPACION_POLITICA"], as_index=False)
         .agg(votos=("VOTOS", "sum"),
              departamento=("DEPARTAMENTO", "first"),
              provincia=("PROVINCIA", "first"),
              distrito=("DISTRITO", "first")))
    # Los CSV actuales tienen un solo TIPO_AGRUPACION por distrito-partido. Esta
    # seleccion tambien fija una regla reproducible si una fuente futura lo viola.
    tipos = (d.groupby(["UBIGEO", "AGRUPACION_POLITICA", "TIPO_AGRUPACION"], as_index=False)
             .agg(votos_tipo=("VOTOS", "sum"))
             .sort_values(
                 ["UBIGEO", "AGRUPACION_POLITICA", "votos_tipo", "TIPO_AGRUPACION"],
                 ascending=[True, True, False, True], kind="stable",
             )
             .drop_duplicates(["UBIGEO", "AGRUPACION_POLITICA"])
             .drop(columns="votos_tipo"))
    g = g.merge(tipos, on=["UBIGEO", "AGRUPACION_POLITICA"], how="left", validate="one_to_one")
    g = g.sort_values(["UBIGEO", "votos"], ascending=[True, False], kind="stable")
    g["rank"] = g.groupby("UBIGEO").cumcount() + 1
    top = g[g["rank"] <= 2].copy()
    wide = top.pivot(
        index="UBIGEO", columns="rank",
        values=["votos", "AGRUPACION_POLITICA", "TIPO_AGRUPACION"],
    )
    wide.columns = [f"{a}_{b}" for a, b in wide.columns]
    wide = wide.reset_index()
    wide = wide.rename(columns={"votos_1": "votos_1ro", "votos_2": "votos_2do",
                                 "AGRUPACION_POLITICA_1": "partido_1ro",
                                 "AGRUPACION_POLITICA_2": "partido_2do",
                                 "TIPO_AGRUPACION_1": "tipo_agrupacion_1ro",
                                 "TIPO_AGRUPACION_2": "tipo_agrupacion_2do"})
    wide["votos_2do"] = wide["votos_2do"].fillna(0)
    wide["margin_of_victory"] = (wide["votos_1ro"] - wide["votos_2do"]) / (
        wide["votos_1ro"] + wide["votos_2do"]).replace(0, pd.NA)
    wide["margin_votes"] = wide["votos_1ro"] - wide["votos_2do"]
    wide["anio_eleccion"] = year
    meta = g.drop_duplicates("UBIGEO")[["UBIGEO", "departamento", "provincia", "distrito"]]
    wide = wide.merge(meta, on="UBIGEO", how="left")
    return wide[["UBIGEO", "anio_eleccion", "departamento", "provincia", "distrito",
                 "partido_1ro", "partido_2do", "tipo_agrupacion_1ro", "tipo_agrupacion_2do",
                 "votos_1ro", "votos_2do", "margin_of_victory", "margin_votes"]]


def apply_ubigeo_inei(out: pd.DataFrame) -> pd.DataFrame:
    """Map ONPE/RENIEC codes to the canonical INEI UBIGEO using the versioned table."""
    eq_path = RAW / "ubigeo" / "ubigeo_reniec_inei_equivalencia.csv"
    if not eq_path.is_file():
        raise FileNotFoundError(
            f"Falta {eq_path}: corre src/00b_build_reniec_inei_equivalence.py antes de Fase 2"
        )
    eq = pd.read_csv(eq_path, dtype=str)[["ubigeo_onpe", "ubigeo_inei", "match_method"]]
    out = out.rename(columns={"UBIGEO": "ubigeo_onpe"})
    out = out.merge(eq, on="ubigeo_onpe", how="left")
    unmapped = out["ubigeo_inei"].isna()
    if unmapped.any():
        print(f"[FASE 2] {out.loc[unmapped, 'ubigeo_onpe'].nunique()} distritos ONPE sin UBIGEO INEI; quedan con ubigeo_inei NaN")
    return out


def missing_breakdown(out: pd.DataFrame) -> pd.DataFrame:
    """Districts present in the INEI catalogue but absent from a given ONPE election:
    distinguish provincial capitals (no district election), districts created later,
    and genuinely missing ones. Uses the full INEI catalogue of the panel (1642)."""
    panel = pd.read_parquet(INTERIM / "panel_2015_2022_norm.parquet")
    cat = panel[["UBIGEO", "depto_norm", "prov_norm", "dist_norm"]].dropna(subset=["UBIGEO"]).drop_duplicates("UBIGEO")
    # districts represented in the earliest ONPE election (2010): if absent there
    # but present later they are districts created after 2010 (re-coded).
    early = set(out.loc[(out["anio_eleccion"] == 2010) & out["ubigeo_inei"].notna(), "ubigeo_inei"])
    rows = []
    for year, sub in out.groupby("anio_eleccion"):
        have = set(sub.loc[sub["ubigeo_inei"].notna(), "ubigeo_inei"])
        miss = cat.loc[~cat["UBIGEO"].isin(have)].copy()
        # provincial capital heuristic: district with the same name as its province
        miss["es_capital_provincial"] = miss["prov_norm"].eq(miss["dist_norm"])
        miss["creado_posterior"] = miss["UBIGEO"].isin(early) if year == 2010 else False
        # not eligible / no election recorded in ONPE for that year (rest)
        rows.append({
            "anio_eleccion": int(year),
            "n_en_onpe": int(sub["ubigeo_inei"].nunique()),
            "n_faltantes_vs_panel": int(len(miss)),
            "n_capitales_provinciales": int(miss["es_capital_provincial"].sum()),
            "n_creados_posterior": int(miss["creado_posterior"].sum()),
            "n_resto_faltante": int((~miss["es_capital_provincial"] & ~miss["creado_posterior"]).sum()),
        })
    return pd.DataFrame(rows)


def _norm_party(value: object) -> str:
    """Normalise party names for ONPE<->JNE comparison: strip accents, punctuation
    (JNE file has 'FUERZA POPULAR.') and fix known OCR/typo variants ('MOVIMENTO')."""
    import re
    import unicodedata
    s = unicodedata.normalize("NFKD", str(value))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[.,;:]", " ", s)
    s = re.sub(r"[\s_\-]+", " ", s).strip().upper()
    s = s.replace("MOVIMENTO", "MOVIMIENTO")
    return s


def add_onpe_jne_match(out: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Boolean onpe_jne_match: ONPE winning party equals the JNE mayor's party.
    Returns (out with the column, mismatches dataframe for 2014/2018)."""
    out["onpe_jne_match"] = (
        out["partido_1ro"].map(_norm_party) == out["mayor_partido"].map(_norm_party)
    )
    status = pd.Series("no_jne_year", index=out.index, dtype="object")
    has_jne = out["mayor_partido"].notna()
    status[has_jne & out["onpe_jne_match"]] = "match"
    status[has_jne & ~out["onpe_jne_match"]] = "mismatch"
    status[out["anio_eleccion"].eq(2010)] = "no_jne_year"
    status[out["anio_eleccion"].isin([2014, 2018]) & ~has_jne] = "jne_missing"
    out["onpe_jne_status"] = status
    sel = out.loc[out["anio_eleccion"].isin([2014, 2018]) & out["mayor_partido"].notna()]
    mism = sel.loc[~sel["onpe_jne_match"]].copy()
    mism = mism[[
        "ubigeo_inei", "ubigeo_onpe", "anio_eleccion", "departamento", "provincia", "distrito",
        "partido_1ro", "partido_2do", "margin_of_victory", "mayor_partido",
        "mayor_nombres", "mayor_apellido_paterno", "mayor_apellido_materno", "mayor_id",
    ]]
    mism["nota"] = ("partido ganador ONPE != partido del alcalde electo JNE; "
                    "puede ser alianza/coalicion o elección complementaria; revisar manualmente")
    return out, mism


def compute_running_var(
    margin: pd.Series,
    exp_winner: pd.Series,
    exp_runnerup: pd.Series,
) -> pd.Series:
    """Signed distance to the threshold of the +experiencia contrast.

    running_var = margin_of_victory of the MORE-EXPERIENCED candidate:
    positive when the more-experienced candidate won (exp_winner > exp_runnerup),
    negative when the more-experienced candidate lost (exp_winner < exp_runnerup),
    NaN when the two candidates tie in experience or experience is missing.
    """
    margin = pd.to_numeric(margin, errors="coerce")
    ew = pd.to_numeric(exp_winner, errors="coerce")
    er = pd.to_numeric(exp_runnerup, errors="coerce")
    verdict = pd.Series(pd.NA, index=margin.index, dtype="object")
    verdict[ew > er] = 1
    verdict[ew < er] = -1
    return (margin * pd.to_numeric(verdict, errors="coerce")).astype(float)


def attach_jne_winner(out: pd.DataFrame) -> pd.DataFrame:
    """Attach JNE elected-mayor identity (DNI, name, party) for 2014/2018 from the JNE
    open-data 'Autoridades Electas' file (UBIGEO in RENIEC code -> mapped to INEI).
    This gives mayor_id and re-election (same DNI winning 2014 and 2018). No CV/experience
    data: those columns stay NaN until a JNE CV source exists."""
    path = RAW / "jne" / "autoridades_electas_2025.xls"
    if not path.is_file():
        print("[FASE 2] autoridades electas JNE ausente; mayor_id queda NaN")
        return out
    j = pd.read_excel(path, dtype=str)
    j = j[j["CARGO"].str.upper().str.strip().eq("ALCALDE DISTRITAL")]
    j = j[j["ANIOELECCION"].astype(str).isin(["2014", "2018"])]
    j["ubigeo_onpe"] = j["UBIGEO"].astype(str).str.replace(r"\.0$", "", regex=True).str.zfill(6)
    eq_path = RAW / "ubigeo" / "ubigeo_reniec_inei_equivalencia.csv"
    eq = pd.read_csv(eq_path, dtype=str)[["ubigeo_onpe", "ubigeo_inei"]]
    j = j.merge(eq, on="ubigeo_onpe", how="left")
    j["anio_eleccion"] = pd.to_numeric(j["ANIOELECCION"])
    j = j.rename(columns={"DOCUMENTOIDENTIDAD": "mayor_id", "NOMBRES": "mayor_nombres",
                          "APELLIDOPATERNO": "mayor_apellido_paterno",
                          "APELLIDOMATERNO": "mayor_apellido_materno",
                          "ORGANIZACIONPOLITICA": "mayor_partido"})
    j = j.drop_duplicates(["ubigeo_inei", "anio_eleccion"])
    out = out.merge(
        j[["ubigeo_inei", "anio_eleccion", "mayor_id", "mayor_nombres",
           "mayor_apellido_paterno", "mayor_apellido_materno", "mayor_partido"]],
        on=["ubigeo_inei", "anio_eleccion"], how="left",
    )
    # re-election: same DNI winning in more than one election (2014 -> 2018)
    ids = out.drop_duplicates(["ubigeo_inei", "anio_eleccion"]).dropna(subset=["mayor_id"])
    dup = ids.groupby(["ubigeo_inei", "mayor_id"]).size().gt(1)
    out = out.merge(dup.rename("reelected").reset_index(), on=["ubigeo_inei", "mayor_id"], how="left")
    return out


def main() -> int:
    INTERIM.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)
    frames = []
    for year in YEARS:
        if not (ONPE / f"erm{year}_municipal_distrital.zip").is_file():
            print(f"[FASE 2] falta el ZIP ONPE {year}; se omite")
            continue
        frames.append(district_results(year))
    if not frames:
        print("[FASE 2] sin insumos ONPE en data/raw/onpe/")
        return 2
    out = pd.concat(frames, ignore_index=True)
    out = apply_ubigeo_inei(out)
    out = attach_jne_winner(out)
    out, mismatches = add_onpe_jne_match(out)
    mismatches.to_csv(REPORTS / "onpe_jne_winner_mismatches.csv", index=False)
    print(f"[FASE 2] mismatches ONPE<->JNE 2014/2018: {len(mismatches)}")
    for col in ("exp_winner", "exp_runnerup", "edu_winner", "edu_runnerup", "running_var"):
        out[col] = np.nan
    # when CV data arrives (see config/jne_cv_schema.md) exp_winner/exp_runnerup get filled
    # and running_var is derived with compute_running_var(...)

    # Reelection proxy: same winning party in 2010 and 2014/2018 (documented).
    base = out.drop_duplicates(["ubigeo_inei", "anio_eleccion"])
    w = base.pivot(index="ubigeo_inei", columns="anio_eleccion", values="partido_1ro")
    out["same_party_as_2010"] = pd.NA
    for year in (2014, 2018):
        if year in w.columns and 2010 in w.columns:
            same = (w[year] == w[2010])
            out.loc[out["anio_eleccion"].eq(year), "same_party_as_2010"] = (
                out.loc[out["anio_eleccion"].eq(year), "ubigeo_inei"].map(same).astype("boolean").to_numpy()
            )
    out.to_parquet(INTERIM / "onpe_district_margins.parquet", index=False)
    out.to_csv(INTERIM / "onpe_district_margins.csv", index=False)

    summary = []
    for year, d in out.groupby("anio_eleccion"):
        m = d["margin_of_victory"].dropna()
        summary.append({
            "anio_eleccion": int(year),
            "n_distritos": int(len(d)),
            "n_margen_valido": int(len(m)),
            "median_margin": float(m.median()),
            "n_le_0_02": int((m.abs() <= 0.02).sum()),
            "n_le_0_05": int((m.abs() <= 0.05).sum()),
            "n_le_0_10": int((m.abs() <= 0.10).sum()),
        })
    summary_df = pd.DataFrame(summary)
    summary_df.to_csv(REPORTS / "rdd_margin_summary.csv", index=False)
    missing_breakdown(out).to_csv(REPORTS / "rdd_missing_breakdown.csv", index=False)
    targets = out.loc[out["anio_eleccion"].isin([2014, 2018]) & (out["margin_of_victory"].abs() <= 0.10),
                      ["anio_eleccion", "ubigeo_inei", "ubigeo_onpe", "partido_1ro", "partido_2do",
                       "margin_of_victory"]].sort_values(["anio_eleccion", "margin_of_victory"])
    targets.to_csv(REPORTS / "rdd_close_elections_targets.csv", index=False)
    print(f"[FASE 2] close-election targets (|margen|<=0.10, 2014/2018): {len(targets)}")

    # JNE CV merge stub: keys expected once data/raw/jne/cv_candidatos_municipales_distrital.xlsx exists.
    cv = RAW / "jne" / "cv_candidatos_municipales_distrital.xlsx"
    if cv.is_file():
        c = pd.read_excel(cv)
        print(f"[FASE 2] CV JNE presente con columnas: {list(c.columns)}")
    else:
        print("[FASE 2] CV JNE ausente: columna exp_winner/exp_runnerup queda NaN y lista para enchufar")

    print(summary_df.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
