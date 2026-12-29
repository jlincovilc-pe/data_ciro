"""Fase 3 — Capacidad administrativa RENAMU (INEI) 2015–2022.

Insumos: data/raw/renamu/renamu_<año>.zip
- 2021 y 2022: base única con columnas P19*_T (personal total y por categoría).
  Se extraen: personal_total (P19D_T), personal_profesional (P19_2_T),
  personal_tecnico (P19_3_T), personal_empleado (P19_1_T), más banderas de
  instrumentos (P19_Portal / organigrama si existe).
- 2015–2020: el ZIP está dividido por módulos; la extracción de personal se
  hace con la misma lógica P19/Potros cuando exista y se reporta la ausencia.

Salida: data/interim/renamu_capacity.parquet con (UBIGEO, anio, variables).
No imputa valores: los faltantes quedan NaN y se reportan por año.
"""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import INTERIM, RAW, REPORTS  # noqa: E402

RENAMU = RAW / "renamu"
YEARS = range(2015, 2024)

# Variable names by RENAMU questionnaire vintage (discovered inspecting every CSV):
#   2015-2017: personal = P21_T total, P21_1_T..P21_7_T breakdown, P21D_T dummy
#              (2017 also has P21D_T/P21M_T as direct "total personal").
#   2018-2019: P20D_T total, P20_1_T.. etc.
#   2020-2022: P19D_T total, P19_1_T etc.
# Each year: (module file or None, total column) per the actual column names found.
# anio_referencia = calendar year the "al 31 de diciembre" question actually refers to.
# Verified in every RENAMU dictionary PDF: the staff block asks "Personal de la
# municipalidad, al 31 de diciembre del <anio_encuesta-1>" in all 2015-2022 surveys
# (2015->2014, 2016->2015, 2017->2016, 2018->2017, 2019->2018, 2020->2019, 2021->2020,
# 2022->2021). Every calendar year 2014-2021 has exactly one survey -> unique key
# (UBIGEO, anio_referencia).
YEAR_STAFF = {
    2015: {"file": "499-Modulo729/C12.csv", "total": "P21_T",  "anio_referencia": 2014},
    2016: {"file": "538-Modulo729/C12.csv", "total": "P21_T",  "anio_referencia": 2015},
    2017: {"file": "594-Modulo729/C12.csv", "total": "P21D_T", "anio_referencia": 2016},
    2018: {"file": "624-Modulo1343/C05.csv", "total": "P20D_T", "anio_referencia": 2017},
    2019: {"file": "656-Modulo1484/C03.csv", "total": "P20D_T", "anio_referencia": 2018},
    2020: {"file": "730-Modulo1589/C03.csv", "total": "P19D_T", "anio_referencia": 2019},
    2021: {"file": None, "total": "P19D_T", "anio_referencia": 2020},
    2022: {"file": None, "total": "P19D_T", "anio_referencia": 2021},
    2023: {"file": None, "total": "P19D_T", "anio_referencia": 2022},
}

# Locación de Servicios columns (block removed from the questionnaire in 2020).
LOCACION_COLS = {
    2015: ("P21_SM", "P21_SH"), 2016: ("P21_SM", "P21_SH"), 2017: ("P21D_SM", "P21D_SH"),
    2018: ("P20D_SM", "P20D_SH"), 2019: ("P20D_SM", "P20D_SH"),
}


def _read_source(year: int) -> pd.DataFrame:
    """Read the module CSV containing the staff-count variables for that year."""
    path = RENAMU / f"renamu_{year}.zip"
    z = zipfile.ZipFile(path)
    spec = YEAR_STAFF[year]
    if spec["file"] is None:
        csvs = [n for n in z.namelist() if n.endswith(".csv")]
        name = csvs[0]
    else:
        name = [n for n in z.namelist() if n.endswith(spec["file"])]
        if not name:
            raise FileNotFoundError(f"RENAMU {year}: módulo {spec['file']} no existe en el ZIP")
        name = name[0]
    encoding = "utf-8" if year == 2022 else "latin1"
    return pd.read_csv(z.open(name), sep=";", encoding=encoding, dtype=str)


def extract_year(year: int) -> pd.DataFrame:
    d = _read_source(year)
    d.columns = [str(c).strip().lstrip("\ufeff") for c in d.columns]
    low = {c.lower(): c for c in d.columns}
    ucol = low.get("ubigeo", low.get("idmunici"))
    if ucol is None:
        return pd.DataFrame()
    total_col = YEAR_STAFF[year]["total"]
    out = pd.DataFrame({
        "UBIGEO": d[ucol].astype(str).str.strip().str.zfill(6),
        "anio": year,
        "anio_encuesta": year,
        "anio_referencia": YEAR_STAFF[year]["anio_referencia"],
    })
    out["personal_total"] = pd.to_numeric(d[total_col], errors="coerce") if total_col in d.columns else pd.NA
    # Vintage-specific category labels (verified against the RENAMU dictionaries):
    #   P?_1_T = Funcionarios/Directivos; P?_2_T = Empleados/Profesionales;
    #   P?_3_T = Empleados/Tecnicos (only 2020+); etc.
    # We keep stable names only where the label means the same thing.
    mapping = {
        "personal_directivos": "P21_1_T" if year <= 2017 else ("P20_1_T" if year <= 2019 else "P19_1_T"),
        "personal_profesional": "P21_2_T" if year <= 2017 else ("P20_2_T" if year <= 2019 else "P19_2_T"),
        "personal_tecnico": "P19_3_T" if year >= 2020 else None,
    }
    for dst, src in mapping.items():
        out[dst] = pd.to_numeric(d[src], errors="coerce") if (src and src in d.columns) else pd.NA
    # Locación: encuestas 2015–2019 (panel years 2015–2018; encuesta 2020+ = NaN).
    if year in LOCACION_COLS:
        c1, c2 = LOCACION_COLS[year]
        if c1 in d.columns and c2 in d.columns:
            out["personal_locacion_servicios"] = (
                pd.to_numeric(d[c1], errors="coerce").fillna(0)
                + pd.to_numeric(d[c2], errors="coerce").fillna(0)
            )
        else:
            out["personal_locacion_servicios"] = float("nan")
    else:
        out["personal_locacion_servicios"] = float("nan")
    # Planilla: total menos locación en encuestas 2015–2019 (panel 2015–2018);
    # total en encuesta 2020+ (panel 2019+), cuando el bloque de terceros desaparece.
    if year <= 2019:
        out["personal_planilla_homogeneo"] = out["personal_total"] - out["personal_locacion_servicios"]
    else:
        out["personal_planilla_homogeneo"] = out["personal_total"]
    # keep only valid 6-digit UBIGEO
    out = out[out["UBIGEO"].str.fullmatch(r"\d{6}")]
    return out


def main() -> int:
    INTERIM.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)
    frames = []
    for year in YEARS:
        if not (RENAMU / f"renamu_{year}.zip").is_file():
            print(f"[FASE 3] falta RENAMU {year}")
            continue
        f = extract_year(year)
        if f.empty:
            print(f"[FASE 3] RENAMU {year}: sin columnas P19/P54 en los módulos disponibles")
            continue
        frames.append(f)
        print(f"[FASE 3] RENAMU {year}: {len(f)} filas, columnas {[c for c in f.columns if c not in ('UBIGEO','anio')]}")
    if not frames:
        print("[FASE 3] sin datos RENAMU extraíbles")
        return 2
    out = pd.concat(frames, ignore_index=True, sort=False)
    keys = ["UBIGEO", "anio"]
    out = out.groupby(keys, as_index=False).first()
    out.to_parquet(INTERIM / "renamu_capacity.parquet", index=False)
    out.to_csv(INTERIM / "renamu_capacity.csv", index=False)

    miss = out.melt(id_vars=keys, var_name="variable", value_name="valor")
    miss = miss[~miss["variable"].isin(["anio_encuesta", "anio_referencia"])]
    miss["missing"] = miss["valor"].isna()
    mt = (miss.groupby(["anio", "variable"], as_index=False)
          .agg(n=("valor", "size"), n_missing=("missing", "sum")))
    mt["missing_rate"] = mt["n_missing"] / mt["n"]
    mt.to_csv(REPORTS / "renamu_missing_by_year.csv", index=False)
    print(mt.to_string(index=False))

    # Continuity diagnostics: level by year and share over personal_total.
    rows = []
    for year, g in out.groupby("anio"):
        total = pd.to_numeric(g["personal_total"], errors="coerce")
        for var in ("personal_total", "personal_directivos", "personal_profesional", "personal_tecnico"):
            vals = pd.to_numeric(g[var], errors="coerce")
            share = vals.div(total.where(total > 0))
            rows.append({
                "anio": int(year),
                "variable": var,
                "n_distritos": int(vals.notna().sum()),
                "pct_missing": float(vals.isna().mean()),
                "media": float(vals.mean()) if vals.notna().any() else float("nan"),
                "mediana": float(vals.median()) if vals.notna().any() else float("nan"),
                "p90": float(vals.quantile(0.9)) if vals.notna().any() else float("nan"),
                "share_promedio_vs_total": float(share.mean()) if share.notna().any() else float("nan"),
                "vintage": "P21 (2015-2017)" if year <= 2017 else ("P20 (2018-2019)" if year <= 2019 else "P19 (2020-2023)"),
            })
    cont = pd.DataFrame(rows)
    cont.to_csv(REPORTS / "renamu_series_continuity.csv", index=False)
    print("salto mediano personal_total 2017->2018:",
          float(cont.loc[(cont.variable == "personal_total") & (cont.anio == 2018), "mediana"].iloc[0])
          - float(cont.loc[(cont.variable == "personal_total") & (cont.anio == 2017), "mediana"].iloc[0]))
    print("salto mediano personal_total 2019->2020:",
          float(cont.loc[(cont.variable == "personal_total") & (cont.anio == 2020), "mediana"].iloc[0])
          - float(cont.loc[(cont.variable == "personal_total") & (cont.anio == 2019), "mediana"].iloc[0]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
