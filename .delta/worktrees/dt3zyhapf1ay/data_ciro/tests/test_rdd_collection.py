"""Contratos de los lotes de recoleccion, calculados desde los insumos reales."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import export_rdd_collection as collection  # noqa: E402


@pytest.fixture(scope="module")
def targets():
    paths = [
        collection.INTERIM / "onpe_district_margins.parquet",
        collection.PROCESSED / "master_panel.parquet",
    ]
    if not all(path.is_file() for path in paths):
        pytest.skip("Faltan parquet reales para validar la coleccion RDD")
    onpe, panel = collection._load_inputs()
    return onpe, collection.build_targets(onpe, panel)


def test_target_lots_are_disjoint_and_preserve_onpe_identifiers(targets):
    onpe, (lote1, lote2, _) = targets
    assert lote1["anio_eleccion"].value_counts().to_dict() == {2014: 361, 2018: 361}
    assert len(lote1) == 722
    assert len(lote2) == 679
    assert lote2["in_gate0"].sum() == 673
    assert not lote1.merge(lote2, on=["anio_eleccion", "ubigeo_inei"]).shape[0]
    keys = ["anio_eleccion", "ubigeo_inei"]
    for lot in (lote1, lote2):
        assert not lot.duplicated(keys).any()
        source = lot[keys + ["ubigeo_onpe", "mayor_id", "margen"]].merge(
            onpe,
            on=keys,
            how="left",
            validate="one_to_one",
            suffixes=("_lot", ""),
        )
        assert source["ubigeo_onpe_lot"].equals(source["ubigeo_onpe"])
        assert source["mayor_id_lot"].equals(source["mayor_id"])
        pd.testing.assert_series_equal(
            source["margen"], source["margin_of_victory"], check_names=False
        )


def test_calibration_is_reproducible_and_balanced_by_year_tercile(targets):
    _, (_, _, close) = targets
    first = collection.build_calibration_sample(close)
    second = collection.build_calibration_sample(close)
    pd.testing.assert_frame_equal(first, second)
    assert len(first) == 30
    assert first["anio_eleccion"].value_counts().to_dict() == {2014: 15, 2018: 15}
    terciles = close.groupby("anio_eleccion")["margin_of_victory"].transform(
        lambda values: pd.qcut(values, 3, labels=False)
    )
    expected = close.assign(tercile=terciles)
    selected = first.merge(
        expected[["anio_eleccion", "ubigeo_inei", "tercile"]],
        on=["anio_eleccion", "ubigeo_inei"],
        validate="one_to_one",
    )
    counts = selected.groupby(["anio_eleccion", "tercile"]).size()
    assert len(counts) == 6
    assert counts.eq(5).all()


def test_calibration_has_requested_fields_and_empty_manual_audit(targets):
    _, (_, _, close) = targets
    sample = collection.build_calibration_sample(close)
    assert sample.columns.tolist() == collection.CALIBRATION_COLUMNS
    assert sample[collection.AUDIT_COLUMNS].eq("").all().all()
    assert sample["ubigeo_onpe"].str.fullmatch(r"\d{6}").all()
    assert sample["mayor_id"].notna().all()
