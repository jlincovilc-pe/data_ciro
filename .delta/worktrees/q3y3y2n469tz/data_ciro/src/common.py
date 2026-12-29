"""Shared helpers for the replication pipeline (normalisation, UBIGEO lookup, I/O)."""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
INTERIM = ROOT / "data" / "interim"
PROCESSED = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"

BASE_XLSX = ROOT / "data" / "TESIS_PhD2 - DICOTOMICA.xlsx"
UBIGEO_CATALOG_CANDIDATES = [
    RAW / "ubigeo" / "ubigeo_catalogo.csv",
    RAW / "ubigeo" / "ubigeo_catalogo.xlsx",
    RAW / "ubigeo" / "ubigeo_inei.csv",
    RAW / "ubigeo" / "ubigeo_inei.xlsx",
    RAW / "ubigeo" / "ubigeo_catalogo_derivado.csv",
]

DEPT_COL = "DEPARTAMENTOS"
PROV_COL = "PROVINICIAS"   # source spelling, double I
dist_col = "DISTRITOS"


def norm_text(value: object) -> str:
    """Uppercase, strip accents and collapse whitespace. Empty string for missing."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"\s+", " ", text).strip().upper()
    return text


def load_base() -> pd.DataFrame:
    """Read the archived workbook (DATA sheet) without modifying it."""
    frame = pd.read_excel(BASE_XLSX, sheet_name="DATA")
    frame = frame.loc[:, [c for c in frame.columns if not str(c).startswith("Unnamed")]]
    return frame


def find_ubigeo_catalog() -> Path | None:
    for path in UBIGEO_CATALOG_CANDIDATES:
        if path.is_file():
            return path
    return None


def load_ubigeo_catalog(path: Path | None = None) -> pd.DataFrame | None:
    """Load the official UBIGEO catalogue if present, else None.

    Expected columns (any spelling, matched case-insensitively after norm_text):
    UBIGEO, DEPARTAMENTO, PROVINCIA, DISTRITO.  No codes are invented when the
    catalogue is absent.
    """
    path = path or find_ubigeo_catalog()
    if path is None:
        return None
    if path.suffix.lower() in {".xlsx", ".xls"}:
        raw = pd.read_excel(path, dtype=str)
    else:
        raw = pd.read_csv(path, dtype=str)
    cols = {norm_text(c): c for c in raw.columns}
    wanted = {
        "UBIGEO": next((cols[k] for k in ("UBIGEO", "CODIGO", "COD_UBIGEO") if k in cols), None),
        "DEPARTAMENTO": next((cols[k] for k in ("DEPARTAMENTO", "NOMBRE_DEPARTAMENTO", "DPTO") if k in cols), None),
        "PROVINCIA": next((cols[k] for k in ("PROVINCIA", "NOMBRE_PROVINCIA", "PROV") if k in cols), None),
        "DISTRITO": next((cols[k] for k in ("DISTRITO", "NOMBRE_DISTRITO", "DIST") if k in cols), None),
    }
    missing = [k for k, v in wanted.items() if v is None]
    if missing:
        raise ValueError(f"Catálogo UBIGEO sin columnas esperadas: {missing}")
    out = pd.DataFrame({k: raw[v] for k, v in wanted.items()})
    out["UBIGEO"] = out["UBIGEO"].astype(str).str.strip().str.zfill(6)
    for col in ("DEPARTAMENTO", "PROVINCIA", "DISTRITO"):
        out[col] = out[col].map(norm_text)
    out = out.drop_duplicates(subset=["UBIGEO", "DEPARTAMENTO", "PROVINCIA", "DISTRITO"])
    return out


def norm_key(value: object) -> str:
    """Like norm_text but also treats underscores/hyphens as spaces (source keys)."""
    text = norm_text(value)
    return re.sub(r"[\s_\-]+", " ", text).strip()
