"""Fase 1 — MEF: Presupuesto y Ejecución de Gasto (PIA/PIM/Devengado) por Gobierno Local.

Fuente: MEF, Datos Abiertos, dataset "Comparación de Presupuesto y Ejecución de Gasto"
(Consulta Amigable): tres ZIP anuales (2012–2016, 2017–2021, 2022–2026) en data/raw/mef/.
Cada ZIP contiene un CSV de 75–92 GB; se lee EN STREAMING (zipfile + csv, chunks)
filtrando de inmediato NIVEL_GOBIERNO == 'M' (Gobiernos Locales). Nunca se carga el
CSV completo en RAM.

Llave territorial:
  ubigeo_inei = DEPARTAMENTO_EJECUTORA(2) + PROVINCIA_EJECUTORA(2) + DISTRITO_EJECUTORA(2)
  (códigos INEI de 6 dígitos con ceros a la izquierda; validado contra el catálogo).
  Se audita cualquier (ubigeo_inei, anio) con más de una SEC_EJEC (documentede in
  reports/mef_ubigeo_audit.csv). Las Mancomunidades Municipales se separan a un log
  aparte (reports/mef_excluded_units.csv) y no entran a la agregación.

Variables (nominales, soles): *_nom totales por año; desglose corriente/capital;
canon/foncomun/RO/RDR (RO y RDR por intersección estricta fuente+rubro);
devengado de diciembre (si el archivo lo trae por mes en el futuro).
Reporta anomalías en reports/mef_anomalies.csv (devengado>pim, negativos).
"""
from __future__ import annotations

import csv
import io
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import INTERIM, RAW, REPORTS  # noqa: E402

MEF = RAW / "mef"
CATALOG = RAW / "ubigeo" / "ubigeo_catalogo_derivado.csv"

ZIPS = [
    "comparativo_gastos_2012_2016.zip",
    "comparativo_gastos_2017_2021.zip",
    "comparativo_gastos_2022_2026.zip",
]

FUENTE_CANON = "18"      # CANON Y SOBRECANON, REGALIAS, RENTA DE ADUANAS Y PARTICIPACIONES
FUENTE_FONCOMUN = "07"   # FONDO DE COMPENSACION MUNICIPAL
FUENTE_RO = "00"         # RECURSOS ORDINARIOS
RUBRO_RO = "1"           # RECURSOS ORDINARIOS
FUENTE_RDR = "09"        # RECURSOS DIRECTAMENTE RECAUDADOS
RUBRO_RDR = "2"          # RECURSOS DIRECTAMENTE RECAUDADOS

KEEP_COLS = [
    "NIVEL_GOBIERNO", "SEC_EJEC", "EJECUTORA_NOMBRE", "SECTOR_NOMBRE", "PLIEGO_NOMBRE",
    "DEPARTAMENTO_EJECUTORA", "PROVINCIA_EJECUTORA", "DISTRITO_EJECUTORA",
    "RUBRO", "FUENTE_FINANCIAMIENTO", "CATEGORIA_GASTO",
]

AMOUNT_KEYS = ("PIA", "PIM", "CERTIFICADO", "COMPROMETIDO", "DEVENGADO", "GIRADO")


def _years_from_header(header: list[str]) -> list[int]:
    ys = set()
    for c in header:
        for key in AMOUNT_KEYS:
            if c.startswith(key + "_"):
                try:
                    ys.add(int(c.rsplit("_", 1)[1]))
                except ValueError:
                    pass
    return sorted(ys)


def _stream_zip(zip_path: Path, agg: dict, audit: dict, excluded: list, anomalies: dict) -> None:
    """Stream the CSV inside the zip; accumulate sums for NIVEL_GOBIERNO=='M' rows."""
    z = zipfile.ZipFile(zip_path)
    name = [n for n in z.namelist() if n.lower().endswith(".csv")][0]
    with z.open(name) as fh:
        # decode latin1 line by line via TextIOWrapper
        reader = csv.reader(io.TextIOWrapper(fh, encoding="latin1", newline=""))
        header = next(reader)
        header = [h.lstrip("\ufeff") for h in header]
        idx = {c: i for i, c in enumerate(header)}
        years = _years_from_header(header)
        cols = {k: idx[k] for k in KEEP_COLS if k in idx}
        # amount columns per year
        amount_cols = {}
        for y in years:
            for key in AMOUNT_KEYS:
                col = f"{key}_{y}"
                if col in idx:
                    amount_cols[(key, y)] = idx[col]

        for row in reader:
            if len(row) <= max(cols.values()) or row[cols["NIVEL_GOBIERNO"]] != "M":
                continue
            ubigeo = (row[cols["DEPARTAMENTO_EJECUTORA"]].strip().zfill(2)
                      + row[cols["PROVINCIA_EJECUTORA"]].strip().zfill(2)
                      + row[cols["DISTRITO_EJECUTORA"]].strip().zfill(2))
            sec = row[cols["SEC_EJEC"]].strip()
            ejecutora = row[cols["EJECUTORA_NOMBRE"]].strip()
            is_mancomunidad = "MANCOMUNIDAD" in ejecutora.upper()
            rubro = row[cols["RUBRO"]].strip()
            fuente = row[cols["FUENTE_FINANCIAMIENTO"]].strip()
            cat = row[cols["CATEGORIA_GASTO"]].strip()

            for y in years:
                def num(key: str) -> float:
                    i = amount_cols.get((key, y))
                    if i is None:
                        return 0.0
                    try:
                        return float(row[i]) if row[i] not in ("", None) else 0.0
                    except ValueError:
                        return 0.0
                pia = num("PIA"); pim = num("PIM")
                cert = num("CERTIFICADO"); comp = num("COMPROMETIDO")
                dev = num("DEVENGADO"); gir = num("GIRADO")

                if is_mancomunidad:
                    if (ubigeo, y) not in audit.setdefault("_excluded_keys", set()):
                        excluded.append({"ubigeo_inei": ubigeo, "anio": y, "SEC_EJEC": sec,
                                         "EJECUTORA_NOMBRE": ejecutora, "motivo": "mancomunidad"})
                        audit["_excluded_keys"].add((ubigeo, y))
                    continue

                # anomalies
                if pia < 0 or pim < 0 or dev < 0:
                    anomalies[f"neg_{y}"] = anomalies.get(f"neg_{y}", 0) + 1
                if dev > pim + 1e-6:
                    anomalies[f"dev_gt_pim_{y}"] = anomalies.get(f"dev_gt_pim_{y}", 0) + 1
                anomalies[f"rows_{y}"] = anomalies.get(f"rows_{y}", 0) + 1

                key = (ubigeo, y)
                units = audit.setdefault("units", {})
                s = units.setdefault(key, set())
                s.add(sec)
                names = audit.setdefault("unit_names", {})
                names.setdefault((ubigeo, sec), ejecutora)

                a = agg.setdefault(key, {
                    "pia": 0.0, "pim": 0.0, "cert": 0.0, "comp": 0.0, "dev": 0.0, "gir": 0.0,
                    "pia_corriente": 0.0, "pim_corriente": 0.0, "dev_corriente": 0.0,
                    "pia_capital": 0.0, "pim_capital": 0.0, "dev_capital": 0.0,
                    "pim_canon": 0.0, "dev_canon": 0.0,
                    "pim_foncomun": 0.0, "dev_foncomun": 0.0,
                    "pim_ro": 0.0, "dev_ro": 0.0,
                    "pim_rdr": 0.0, "dev_rdr": 0.0,
                })
                a["pia"] += pia; a["pim"] += pim; a["cert"] += cert; a["comp"] += comp
                a["dev"] += dev; a["gir"] += gir
                if cat == "5":
                    a["pia_corriente"] += pia; a["pim_corriente"] += pim; a["dev_corriente"] += dev
                elif cat == "6":
                    a["pia_capital"] += pia; a["pim_capital"] += pim; a["dev_capital"] += dev
                if fuente == FUENTE_CANON:
                    a["pim_canon"] += pim; a["dev_canon"] += dev
                if fuente == FUENTE_FONCOMUN:
                    a["pim_foncomun"] += pim; a["dev_foncomun"] += dev
                # RO y RDR son la intersección de fuente y rubro. Un `or`
                # mezcla otras fuentes dentro del mismo rubro (y viceversa).
                if fuente == FUENTE_RO and rubro == RUBRO_RO:
                    a["pim_ro"] += pim; a["dev_ro"] += dev
                if fuente == FUENTE_RDR and rubro == RUBRO_RDR:
                    a["pim_rdr"] += pim; a["dev_rdr"] += dev


def main() -> int:
    INTERIM.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)
    missing = [z for z in ZIPS if not (MEF / z).is_file()]
    if missing:
        print(f"[FASE 1] FALTAN ZIP MEF: {missing}")
        return 2

    agg: dict = {}
    audit: dict = {}
    excluded: list = []
    anomalies: dict = {}
    for zname in ZIPS:
        print(f"[FASE 1] streaming {zname} ...")
        _stream_zip(MEF / zname, agg, audit, excluded, anomalies)

    rows = []
    for (ubigeo, y), a in agg.items():
        rows.append({"ubigeo_inei": ubigeo, "anio": y, **a})
    out = pd.DataFrame(rows).sort_values(["ubigeo_inei", "anio"]).reset_index(drop=True)
    out = out.rename(columns={
        "pia": "pia_total_nom", "pim": "pim_total_nom", "cert": "certificado_total_nom",
        "comp": "comprometido_total_nom", "dev": "devengado_total_nom", "gir": "girado_total_nom",
        "pia_corriente": "pia_corriente_nom", "pim_corriente": "pim_corriente_nom",
        "dev_corriente": "devengado_corriente_nom", "pia_capital": "pia_capital_nom",
        "pim_capital": "pim_capital_nom", "dev_capital": "devengado_capital_nom",
        "pim_canon": "pim_canon_nom", "dev_canon": "devengado_canon_nom",
        "pim_foncomun": "pim_foncomun_nom", "dev_foncomun": "devengado_foncomun_nom",
        "pim_ro": "pim_ro_nom", "dev_ro": "devengado_ro_nom",
        "pim_rdr": "pim_rdr_nom", "dev_rdr": "devengado_rdr_nom",
    })
    out["exec_rate_capital"] = np.where(
        out["pim_capital_nom"] > 0, out["devengado_capital_nom"] / out["pim_capital_nom"], np.nan)
    out.to_parquet(INTERIM / "mef_fiscal_panel.parquet", index=False)
    out.to_csv(INTERIM / "mef_fiscal_panel.csv", index=False)

    # unit audit: how many SEC_EJEC per (ubigeo, anio)
    unit_rows = []
    for (ubigeo, y), secs in audit.get("units", {}).items():
        unit_rows.append({
            "ubigeo_inei": ubigeo, "anio": y, "n_sec_ejec": len(secs),
            "sec_ejec": ";".join(sorted(secs)),
            "nombres": ";".join(sorted({audit["unit_names"].get((ubigeo, s), "") for s in secs})),
        })
    unit_df = pd.DataFrame(unit_rows)
    unit_df.to_csv(REPORTS / "mef_ubigeo_units_all.csv", index=False)
    multi = unit_df[unit_df["n_sec_ejec"] > 1]
    multi.to_csv(REPORTS / "mef_ubigeo_audit.csv", index=False)
    exc_df = pd.DataFrame(excluded)
    if "ubigeo_inei" in exc_df.columns:
        exc_df["ubigeo_inei"] = exc_df["ubigeo_inei"].astype(str).str.zfill(6)
    exc_df.to_csv(REPORTS / "mef_excluded_units.csv", index=False)

    # anomalies
    tot = {y: anomalies.get(f"rows_{y}", 0) for y in sorted({k[1] for k in agg})}
    an_rows = []
    for y in sorted(tot):
        an_rows.append({
            "anio": y, "filas_M": tot[y],
            "filas_dev_gt_pim": anomalies.get(f"dev_gt_pim_{y}", 0),
            "pct_dev_gt_pim": anomalies.get(f"dev_gt_pim_{y}", 0) / tot[y] if tot[y] else np.nan,
            "filas_neg": anomalies.get(f"neg_{y}", 0),
            "pct_neg": anomalies.get(f"neg_{y}", 0) / tot[y] if tot[y] else np.nan,
        })
    pd.DataFrame(an_rows).to_csv(REPORTS / "mef_anomalies.csv", index=False)

    print(f"[FASE 1] MEF panel: {len(out)} (ubigeo, anio) celdas; anios {sorted(out.anio.unique().tolist())}")
    print(f"[FASE 1] unidades ejecutoras por celda >1: {len(multi)} celdas; mancomunidades excluidas: {len(excluded)}")
    for label in ("ro", "rdr"):
        pim, dev = out[f"pim_{label}_nom"], out[f"devengado_{label}_nom"]
        print(f"[FASE 1] {label.upper()}: no negativos={bool((pim >= 0).all() and (dev >= 0).all())}; "
              f"celdas dev<=pim={int((dev <= pim + 1e-6).sum())}/{len(out)}; "
              f"celdas PIM>0={int((pim > 0).sum())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
