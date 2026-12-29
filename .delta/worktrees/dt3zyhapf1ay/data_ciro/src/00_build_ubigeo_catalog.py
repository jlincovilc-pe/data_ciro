"""Construye data/raw/ubigeo/ubigeo_catalogo_derivado.csv desde RENAMU (INEI).

Fuente: directorio CDIR/Directorio y base principal de los ZIP RENAMU 2015–2022
(INEI, Datos Abiertos: https://www.inei.gob.pe/media/DATOS_ABIERTOS/RENAMU/DATA/<año>.zip).
Cada fila es UBIGEO (idmunici de 6 dígitos) → Departamento|Provincia|Distrito normalizado.
No es el archivo oficial del INEI: es un catálogo derivado, documentado en la cabecera.
"""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, norm_text  # noqa: E402

RENAMU = RAW / "renamu"
OUT = RAW / "ubigeo" / "ubigeo_catalogo_derivado.csv"


def _fix_mojibake(value: str) -> str:
    """RENAMU CSVs are latin1; some names arrive with a stray A before 0x91/0x9a
    (A+0x91 = N-tilde, A+0x9a = U-acute) that norm_text would otherwise strip."""
    if not isinstance(value, str):
        return value
    return value.replace("A" + chr(0x91), chr(0xd1)).replace("A" + chr(0x9a), chr(0xda))


def _norm(value: str) -> str:
    return norm_text(_fix_mojibake(value))


def _read_csv(zip_path: Path, name: str) -> pd.DataFrame:
    z = zipfile.ZipFile(zip_path)
    with z.open(name) as fh:
        return pd.read_csv(fh, sep=";", encoding="latin1", dtype=str)


def _from_cdir(year: int) -> pd.DataFrame:
    path = RENAMU / f"renamu_{year}.zip"
    z = zipfile.ZipFile(path)
    name = [n for n in z.namelist() if n.split("/")[-1].upper() == "CDIR.CSV"][0]
    d = _read_csv(path, name)
    low = {c.lower(): c for c in d.columns}
    dep = low.get("nom_dpto", low.get("departamento"))
    prov = low.get("nom_prov", low.get("provincia"))
    dist = low.get("nom_dist", low.get("distrito"))
    return pd.DataFrame({
        "UBIGEO": d[low["idmunici"]].str.strip().str.zfill(6),
        "DEPARTAMENTO": d[dep].map(_norm),
        "PROVINCIA": d[prov].map(_norm),
        "DISTRITO": d[dist].map(_norm),
        "source_year": year,
    })


def _from_directorio(year: int) -> pd.DataFrame:
    path = RENAMU / f"renamu_{year}.zip"
    z = zipfile.ZipFile(path)
    name = [n for n in z.namelist() if n.split("/")[-1].lower() == "directorio.csv"][0]
    d = _read_csv(path, name)
    low = {c.lower(): c for c in d.columns}
    return pd.DataFrame({
        "UBIGEO": d[low["idmunici"]].str.strip().str.zfill(6),
        "DEPARTAMENTO": d[low["departamento"]].map(_norm),
        "PROVINCIA": d[low["provincia"]].map(_norm),
        "DISTRITO": d[low["distrito"]].map(_norm),
        "source_year": year,
    })


def _from_base(year: int) -> pd.DataFrame:
    path = RENAMU / f"renamu_{year}.zip"
    z = zipfile.ZipFile(path)
    name = [n for n in z.namelist() if n.endswith(".csv")][0]
    encoding = "utf-8" if year == 2022 else "latin1"
    with z.open(name) as fh:
        head = pd.read_csv(fh, sep=";", encoding=encoding, dtype=str, nrows=0)
    use = [c for c in head.columns if c.lower().strip("\ufeff") in
           ("ubigeo", "idmunici", "departamento", "provincia", "distrito")]
    d = pd.read_csv(z.open(name), sep=";", encoding=encoding, dtype=str, usecols=use)
    low = {c.lower().strip("\ufeff"): c for c in d.columns}
    ucol = low.get("ubigeo", low.get("idmunici"))
    return pd.DataFrame({
        "UBIGEO": d[ucol].str.strip().str.zfill(6),
        "DEPARTAMENTO": d[low["departamento"]].map(_norm),
        "PROVINCIA": d[low["provincia"]].map(_norm),
        "DISTRITO": d[low["distrito"]].map(_norm),
        "source_year": year,
    })


def build() -> pd.DataFrame:
    frames = [_from_cdir(y) for y in (2015, 2016, 2017)]
    frames.append(_from_directorio(2018))
    frames += [_from_cdir(y) for y in (2019, 2020)]
    frames += [_from_base(y) for y in (2021, 2022)]
    allrows = pd.concat(frames, ignore_index=True)
    out = (allrows.groupby(["UBIGEO", "DEPARTAMENTO", "PROVINCIA", "DISTRITO"], as_index=False)
           .agg(source_year=("source_year", lambda s: "|".join(map(str, sorted(set(s)))))))
    out["source"] = "RENAMU-INEI-derivado"
    out.to_csv(OUT, index=False)
    total = allrows[["UBIGEO", "DEPARTAMENTO", "PROVINCIA", "DISTRITO"]].drop_duplicates()
    conflicts = (total.groupby(["DEPARTAMENTO", "PROVINCIA", "DISTRITO"])["UBIGEO"]
                 .nunique().gt(1).sum())
    print(f"Catálogo UBIGEO derivado: {len(total)} filas, {total.UBIGEO.nunique()} UBIGEO únicos, "
          f"conflictos de nombre: {int(conflicts)}")
    return total


if __name__ == "__main__":
    build()
