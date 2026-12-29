"""Gate 0 — auditoría de la base y normalización (parcial hasta tener catálogo UBIGEO)."""
import pandas as pd
import pytest

from conftest import find_ubigeo_catalog


def test_gate0_structure(phase0):
    df, audit = phase0
    assert len(df) == 13136
    assert df["dist_id"].nunique() == 1642
    assert df["Años"].nunique() == 8
    assert sorted(df["Años"].unique()) == list(range(2015, 2023))
    assert df.duplicated(subset=["dist_id", "Años"]).sum() == 0


def test_gate0_balance(phase0):
    df, _ = phase0
    assert (df.groupby("dist_id").size() == 8).all()


def test_gate0_norm_columns(phase0):
    df, _ = phase0
    for col in ("depto_norm", "prov_norm", "dist_norm", "dist_id"):
        assert col in df.columns
        assert df[col].notna().all()
    assert (df["dist_id"] == df["depto_norm"] + "|" + df["prov_norm"] + "|" + df["dist_norm"]).all()


def test_gate0_homonyms_are_distinguishable(phase0):
    """Same district name in different provinces must map to different dist_id."""
    df, _ = phase0
    names = df[["dist_norm", "dist_id"]].drop_duplicates()
    shared = names.groupby("dist_norm")["dist_id"].nunique()
    homonyms = shared[shared > 1]
    # There ARE homonymous district names across provinces; each must have its own key.
    assert len(homonyms) > 0
    assert names.groupby("dist_norm").size().max() == names.groupby("dist_norm")["dist_id"].nunique().max()


@pytest.mark.skipif(find_ubigeo_catalog() is None, reason="PENDIENTE_CATALOGO_UBIGEO: falta data/raw/ubigeo/ubigeo_catalogo.{csv,xlsx}")
def test_gate0_ubigeo(phase0):
    df, audit = phase0
    assert df["UBIGEO"].nunique() == 1642
    assert df["UBIGEO"].isna().sum() == 0
    assert df["UBIGEO"].astype(str).str.len().eq(6).all()
    assert df.duplicated(subset=["UBIGEO", "Años"]).sum() == 0
    assert audit["ubigeo"]["status"] == "OK"
