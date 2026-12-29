"""Tabla oficial de equivalencia UBIGEO ONPE/RENIEC -> UBIGEO INEI (llave canónica).

Fuentes:
- ONPE ERM 2010/2014/2018 (con los códigos de distrito que usa la RENIEC/ONPE;
  los departamentos están desfasados: 15=Loreto, 24=Callao, 14=Lima, 07=Cusco).
- Catálogo UBIGEO INEI derivado de RENAMU 2015–2022
  (data/raw/ubigeo/ubigeo_catalogo_derivado.csv; INEI: 16=Loreto, 07=Callao,
  15=Lima, 08=Cusco).

Regla de emparejamiento (en este orden, sin imputar):
1. departamento + provincia + distrito normalizados (nombre) -> muy directo;
2. departamento + distrito normalizados cuando el candidato es único;
3. diccionario versionado config/ubigeo_reniec_inei_overrides.csv para las
   variantes conocidas de grafía (p.ej. PAPAPLAYA, CASPISAPA, PUTUMAYO, etc.).
Cualquier código que no se pueda mapear queda sin fila y se reporta en
reports/ubigeo_reniec_inei_unmatched.csv (no se inventa código).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, REPORTS, ROOT, norm_key  # noqa: E402

ONPE = RAW / "onpe"
CATALOG = RAW / "ubigeo" / "ubigeo_catalogo_derivado.csv"
OVERRIDES = ROOT / "config" / "ubigeo_reniec_inei_overrides.csv"
OUT = RAW / "ubigeo" / "ubigeo_reniec_inei_equivalencia.csv"


def _catalog() -> pd.DataFrame:
    cat = pd.read_csv(CATALOG, dtype=str).dropna(subset=["DEPARTAMENTO"])
    cat = cat.drop_duplicates("UBIGEO").copy()
    for col in ("DEPARTAMENTO", "PROVINCIA", "DISTRITO"):
        cat[f"{col}_n"] = cat[col].map(norm_key)
    return cat


def _onpe_districts() -> pd.DataFrame:
    frames = []
    for year in (2010, 2014, 2018):
        path = ONPE / f"erm{year}_municipal_distrital.zip"
        if not path.is_file():
            continue
        import zipfile
        z = zipfile.ZipFile(path)
        name = [n for n in z.namelist() if n.lower().endswith(".csv")][0]
        with z.open(name) as fh:
            d = pd.read_csv(fh, sep=";", encoding="latin1", dtype=str,
                            usecols=lambda c: c.upper() in {"UBIGEO", "DEPARTAMENTO", "PROVINCIA", "DISTRITO"})
        d.columns = [c.upper() for c in d.columns]
        d["UBIGEO"] = d["UBIGEO"].str.strip().str.zfill(6)
        d = d[d["UBIGEO"].str.fullmatch(r"\d{6}")]
        d["anio_eleccion"] = year
        frames.append(d)
    out = pd.concat(frames, ignore_index=True).drop_duplicates("UBIGEO")
    for col in ("DEPARTAMENTO", "PROVINCIA", "DISTRITO"):
        out[f"{col}_n"] = out[col].map(norm_key)
    return out


def _overrides() -> dict[str, str]:
    if not OVERRIDES.is_file():
        return {}
    df = pd.read_csv(OVERRIDES, dtype=str)
    return dict(zip(df["ubigeo_onpe"].str.zfill(6), df["ubigeo_inei"].str.zfill(6)))


def build() -> pd.DataFrame:
    cat = _catalog()
    on = _onpe_districts()
    on["ubigeo_onpe"] = on["UBIGEO"]

    # 1) dept + prov + distrito (nombre normalizado)
    catx = cat[["UBIGEO", "DEPARTAMENTO_n", "PROVINCIA_n", "DISTRITO_n"]].rename(columns={"UBIGEO": "ubigeo_inei"})
    m1 = on.merge(catx, on=["DEPARTAMENTO_n", "PROVINCIA_n", "DISTRITO_n"], how="left")
    m1["match_method"] = m1["ubigeo_inei"].notna().map({True: "dept+prov+name", False: None})

    # 2) dept + distrito único
    un = m1[m1["ubigeo_inei"].isna()][["ubigeo_onpe", "DEPARTAMENTO_n", "DISTRITO_n"]].drop_duplicates()
    c2 = cat[["UBIGEO", "DEPARTAMENTO_n", "DISTRITO_n"]].rename(columns={"UBIGEO": "cand"})
    cand = un.merge(c2, on=["DEPARTAMENTO_n", "DISTRITO_n"], how="left")
    unique = cand.groupby("ubigeo_onpe")["cand"].nunique()
    uniq_ok = set(unique[unique == 1].index)
    m2 = cand[cand["ubigeo_onpe"].isin(uniq_ok)].drop_duplicates("ubigeo_onpe")
    m1 = m1.merge(m2[["ubigeo_onpe", "cand"]], on="ubigeo_onpe", how="left")
    m1.loc[m1["ubigeo_inei"].isna() & m1["cand"].notna(), "ubigeo_inei"] = m1["cand"]
    m1.loc[m1["match_method"].isna() & m1["ubigeo_inei"].notna(), "match_method"] = "dept+name_unique"

    # 3) overrides versionados
    ov = _overrides()
    if ov:
        miss_ov = m1["ubigeo_inei"].isna() & m1["ubigeo_onpe"].isin(ov)
        m1.loc[miss_ov, "ubigeo_inei"] = m1.loc[miss_ov, "ubigeo_onpe"].map(ov)
        m1.loc[miss_ov, "match_method"] = "override_versionado"

    matched = m1[m1["ubigeo_inei"].notna()].copy()
    # 1-a-1 check: ONPE code -> single INEI code. An INEI code may receive
    # several historical ONPE codes (province redivisions, e.g. 150114 2010
    # and 150903 2018 both = TENIENTE MANUEL CLAVERO 160803): allowed.
    bad1 = matched.groupby("ubigeo_onpe")["ubigeo_inei"].nunique()
    if (bad1 > 1).any():
        raise AssertionError("Un código ONPE mapea a más de un UBIGEO INEI")

    out = matched[["ubigeo_onpe", "ubigeo_inei", "match_method", "DEPARTAMENTO", "PROVINCIA", "DISTRITO"]].copy()
    out = out.rename(columns={"DEPARTAMENTO": "departamento", "PROVINCIA": "provincia", "DISTRITO": "distrito"})
    out["source"] = "ONPE RENIEC <-> INEI RENAMU 2015-2022"
    out.to_csv(OUT, index=False)

    unmatched = m1[m1["ubigeo_inei"].isna()][["ubigeo_onpe", "DEPARTAMENTO", "PROVINCIA", "DISTRITO"]]
    unmatched.to_csv(REPORTS / "ubigeo_reniec_inei_unmatched.csv", index=False)

    print(f"Equivalencia ONPE->INEI: {len(out)} de {on['ubigeo_onpe'].nunique()} distritos ONPE")
    print(f"Métodos: {out['match_method'].value_counts().to_dict()}")
    print(f"Sin mapear: {len(unmatched)}")
    return out


if __name__ == "__main__":
    build()
