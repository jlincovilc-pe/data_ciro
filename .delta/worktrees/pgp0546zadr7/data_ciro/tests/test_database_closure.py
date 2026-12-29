"""Cierre de base RDD: datos reales inmutables y fixtures solo en tmp_path."""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import export_rdd_collection as collection
import ingest_rdd_cvs as ingest
from common import INTERIM, PROCESSED

ROOT = Path(__file__).resolve().parents[1]
COLLECTION = INTERIM / "rdd_collection"
FROZEN_HASHES = {
    PROCESSED / "master_panel.parquet":
        "504983dfbc69854e89a6d5e548b16f319a74d225577e6c5683d97a514065795c",
    INTERIM / "rdd_pre_treatment_covariates.parquet":
        "25022082146168b534f1313dd76b8b5b55d4a295a0aa298ca39eea7c67ca858d",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_onpe_types_and_original_electoral_invariants():
    frame = pd.read_parquet(INTERIM / "onpe_district_margins.parquet")
    assert frame.shape == (4940, 29)
    assert {"tipo_agrupacion_1ro", "tipo_agrupacion_2do"}.issubset(frame.columns)
    for column in ("tipo_agrupacion_1ro", "tipo_agrupacion_2do"):
        assert set(frame[column].dropna()) <= {
            "NACIONAL", "REGIONAL", "PROVINCIAL", "DISTRITAL"
        }
    assert not frame.duplicated(["ubigeo_inei", "anio_eleccion"]).any()
    assert not frame.duplicated(["ubigeo_onpe", "anio_eleccion"]).any()
    assert frame["anio_eleccion"].value_counts().sort_index().to_dict() == {
        2010: 1619, 2014: 1646, 2018: 1675
    }
    assert frame["onpe_jne_status"].value_counts().to_dict() == {
        "match": 3277, "no_jne_year": 1619, "jne_missing": 37, "mismatch": 7
    }
    assert frame["margin_of_victory"].isna().sum() == 13
    # Recompute the original arithmetic, not a hash of the changed parquet container.
    expected = (frame["votos_1ro"] - frame["votos_2do"]) / (
        frame["votos_1ro"] + frame["votos_2do"]
    ).replace(0, np.nan)
    np.testing.assert_allclose(frame["margin_of_victory"], expected, rtol=0, atol=1e-12, equal_nan=True)
    np.testing.assert_array_equal(frame["margin_votes"], frame["votos_1ro"] - frame["votos_2do"])
    csv = pd.read_csv(INTERIM / "onpe_district_margins.csv", dtype=str, keep_default_na=False)
    assert len(csv) == 4940
    selected = ["anio_eleccion", "ubigeo_inei", "ubigeo_onpe", "partido_1ro", "partido_2do", "onpe_jne_status"]
    for column in selected:
        assert csv[column].tolist() == frame[column].fillna("").astype(str).tolist(), column


def test_capture_contract_and_no_overwrite(tmp_path):
    targets_path = COLLECTION / "targets_lote1_bw05.csv"
    targets = pd.read_csv(targets_path, dtype=str, keep_default_na=False)
    capture_path = COLLECTION / "capture_lote1_bw05.csv"
    capture = pd.read_csv(capture_path, dtype=str, keep_default_na=False)
    assert len(capture) == 722
    assert not capture.duplicated(["anio_eleccion", "ubigeo_inei"]).any()
    for column in ("ubigeo_inei", "ubigeo_onpe"):
        assert capture[column].str.fullmatch(r"\d{6}").all()
    assert pd.to_numeric(capture["margen"]).abs().is_monotonic_increasing
    assert set(map(tuple, capture[["anio_eleccion", "ubigeo_inei"]].values)) == set(
        map(tuple, targets[["anio_eleccion", "ubigeo_inei"]].values)
    )
    assert capture[collection.CAPTURE_MANUAL_COLUMNS].eq("").all().all()
    assert capture["priority_rank"].tolist() == [str(number) for number in range(1, 723)]

    # Prove non-overwrite on a temporary target/output, not on the real manual sheet.
    temporary = tmp_path / "capture.csv"
    assert collection.export_capture_lote1(targets_path, temporary) == temporary
    before = (sha256(temporary), temporary.stat().st_mtime_ns)
    assert collection.export_capture_lote1(targets_path, temporary) is None
    assert (sha256(temporary), temporary.stat().st_mtime_ns) == before


def test_ingest_rejects_five_digit_ubigeo(tmp_path):
    calibration = pd.read_csv(COLLECTION / "calibration_sample_30_winners.csv", dtype=str, keep_default_na=False)
    capture = pd.read_csv(COLLECTION / "capture_lote1_bw05.csv", dtype=str, keep_default_na=False)
    calibration.loc[0, "ubigeo_inei"] = "50909"
    calibration_path = tmp_path / "calibration.csv"
    capture_path = tmp_path / "capture.csv"
    calibration.to_csv(calibration_path, index=False)
    capture.to_csv(capture_path, index=False)
    with pytest.raises(ValueError, match="6 digitos"):
        ingest.load_collections(calibration_path, capture_path)


def test_real_empty_dry_run_does_not_modify_files(capsys):
    paths = [
        COLLECTION / "calibration_sample_30_winners.csv",
        COLLECTION / "capture_lote1_bw05.csv",
        INTERIM / "onpe_district_margins.parquet",
    ]
    before = [(sha256(path), path.stat().st_mtime_ns) for path in paths]
    assert ingest.main(["--dry-run"]) == 0
    output = capsys.readouterr().out
    assert "Progreso calibracion: 0/30" in output
    assert "0/722 filas con ambos candidatos completos" in output
    assert "DRY-RUN: no se escribio ningun parquet ni CSV" in output
    assert before == [(sha256(path), path.stat().st_mtime_ns) for path in paths]
    assert not Path(str(INTERIM / "onpe_district_margins.parquet") + ".bak").exists()


def fixture_inputs(tmp_path: Path, concordant_count: int):
    calibration = pd.read_csv(COLLECTION / "calibration_sample_30_winners.csv", dtype=str, keep_default_na=False)
    calibration["concordancia_epgp_jne"] = [
        "CONCORDANTE" if number < concordant_count else "DISCORDANTE_EXPERIENCIA"
        for number in range(30)
    ]
    capture = pd.read_csv(COLLECTION / "capture_lote1_bw05.csv", dtype=str, keep_default_na=False)
    capture["jne_exp_runnerup_manual"] = "2"
    capture["jne_edu_runnerup_manual"] = "11"
    capture_path = tmp_path / "capture.csv"
    calibration_path = tmp_path / "calibration.csv"
    calibration.to_csv(calibration_path, index=False)
    capture.to_csv(capture_path, index=False)
    loaded_calibration, loaded_capture, report = ingest.load_collections(calibration_path, capture_path)
    onpe = pd.read_parquet(INTERIM / "onpe_district_margins.parquet")
    panel = pd.read_parquet(PROCESSED / "master_panel.parquet")
    return loaded_calibration, loaded_capture, report, onpe, panel


def test_27_of_30_uses_epgp_winner_manual_runnerup_and_exact_sign(tmp_path):
    calibration, capture, report, onpe, panel = fixture_inputs(tmp_path, 27)
    updates, stats = ingest.prepare_updates(
        calibration=calibration, capture=capture, report=report, onpe=onpe, panel=panel
    )
    assert stats["mode"] == "EPGP_GANADOR_JNE_SEGUNDO"
    assert stats["complete"] == 722
    assert updates["exp_runnerup"].eq(2).all() and updates["edu_runnerup"].eq(11).all()
    gate = collection._gate0_attributes(panel).set_index(ingest.KEY_COLUMNS)
    keys = pd.MultiIndex.from_frame(capture[ingest.KEY_COLUMNS])
    expected_winner = pd.to_numeric(gate.reindex(keys)["A_EXFP"]).to_numpy()
    np.testing.assert_array_equal(updates["exp_winner"], expected_winner)
    expected = ingest.compute_running_var(
        pd.to_numeric(capture["margen"]), updates["exp_winner"], updates["exp_runnerup"]
    )
    np.testing.assert_array_equal(updates["running_var"], expected)
    assert np.isfinite(updates["running_var"].dropna()).all()
    # Unit sign is inherited from phase 2, including tie and missing-experience NaN.
    probe = ingest.compute_running_var(
        pd.Series([0.20, 0.10, 0.30, 0.40]),
        pd.Series([10.0, 5.0, 5.0, np.nan]),
        pd.Series([5.0, 10.0, 5.0, 2.0]),
    )
    np.testing.assert_allclose(probe, [0.20, -0.10, np.nan, np.nan], equal_nan=True)


def test_26_of_30_requires_both_manual_candidates_without_mixing(tmp_path):
    calibration, capture, report, onpe, panel = fixture_inputs(tmp_path, 26)
    with pytest.raises(ValueError, match="Faltan CVs manuales obligatorios"):
        ingest.prepare_updates(
            calibration=calibration, capture=capture, report=report, onpe=onpe, panel=panel
        )
    capture["jne_exp_winner_manual"] = "5"
    capture["jne_edu_winner_manual"] = "16"
    updates, stats = ingest.prepare_updates(
        calibration=calibration, capture=capture, report=report, onpe=onpe, panel=panel
    )
    assert stats["mode"] == "JNE_GANADOR_Y_SEGUNDO"
    assert updates["exp_winner"].eq(5).all() and updates["edu_winner"].eq(16).all()
    # No EPGP winner can leak into this branch.
    assert updates["exp_winner"].eq(5).all()
    np.testing.assert_allclose(updates["running_var"], pd.to_numeric(capture["margen"]), rtol=0, atol=1e-12)


def test_write_is_idempotent_and_preserves_non_cv_columns(tmp_path):
    calibration, capture, report, onpe, panel = fixture_inputs(tmp_path, 27)
    updates, _ = ingest.prepare_updates(
        calibration=calibration, capture=capture, report=report, onpe=onpe, panel=panel
    )
    path = tmp_path / "onpe.parquet"
    original = onpe.copy()
    original.to_parquet(path, index=False)
    original_csv = original.to_csv(index=False)
    path.with_suffix(".csv").write_text(original_csv, encoding="utf-8")
    first = ingest.write_updates(capture=capture, updates=updates, onpe_path=path)
    pd.testing.assert_frame_equal(original.drop(columns=ingest.UPDATE_COLUMNS), first.drop(columns=ingest.UPDATE_COLUMNS))
    pd.testing.assert_frame_equal(pd.read_parquet(Path(str(path) + ".bak")), original)
    first_values = first[ingest.UPDATE_COLUMNS].copy()
    second = ingest.write_updates(capture=capture, updates=updates, onpe_path=path)
    pd.testing.assert_frame_equal(first, second)
    pd.testing.assert_frame_equal(first_values, second[ingest.UPDATE_COLUMNS])


def test_frozen_panel_shapes_keys_and_hashes():
    for path, expected_hash in FROZEN_HASHES.items():
        assert sha256(path) == expected_hash
    master = pd.read_parquet(PROCESSED / "master_panel.parquet")
    pre = pd.read_parquet(INTERIM / "rdd_pre_treatment_covariates.parquet")
    assert master.shape == (13136, 98) and not master.duplicated(["ubigeo_inei", "anio"]).any()
    assert pre.shape == (3765, 59) and not pre.duplicated(["ubigeo_inei", "eleccion"]).any()
    # This worktree omits large raw/interim inputs. The read-only source checkout
    # retains MEF; verify it there when present without making a project copy.
    source = INTERIM / "mef_fiscal_panel.parquet"
    if not source.is_file() and len(ROOT.parents) > 3 and ROOT.parents[2].name == ".delta":
        source = ROOT.parents[3] / "data/interim/mef_fiscal_panel.parquet"
    if not source.is_file():
        pytest.fail("Falta mef_fiscal_panel.parquet en el worktree y en el checkout fuente")
    mef = pd.read_parquet(source)
    assert mef.shape == (28275, 23) and not mef.duplicated(["ubigeo_inei", "anio"]).any()
    assert sha256(source) == "312e2f1e4145e3511787c8eb42aaf600fc1e93c924299853aaca08a1d22aa2d5"
