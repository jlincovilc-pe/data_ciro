"""Columnas de calidad del panel maestro, sin corregir ni imputar la fuente.

Los atributos ``*_t1`` se toman exclusivamente del primer año de cada mandato.
Las banderas señalan observaciones para revisión; no cambian ninguna variable
original. El módulo es independiente de archivos para permitir pruebas en memoria.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

MANDATE_KEYS = ["ubigeo_inei", "eleccion"]
T1_SOURCES = {
    "mayor_exp_years_t1": "A_EXFP",
    "mayor_exp_cat_t1": "Experiencia",
    "mayor_edu_years_t1": "A_EDUF",
    "mayor_edu_cat_t1": "Nivel_Instrucción",
    "mayor_age_t1": "EDAD",
    "mayor_den_sen_t1": "DEN_SEN",
    "mayor_prof_t1": "PROF",
    "mayor_gen_t1": "GEN",
    "mayor_univ_t1": "UNIV",
}
FLAG_COLUMNS = [
    "flag_exfp_neg_or_jump",
    "flag_exfp_missing_post_t1",
    "flag_edad_jump",
    "flag_eduf_change",
    "flag_univ_prof_change",
    "flag_zon_change",
    "flag_girado_gt_devengado",
    "flag_renamu_missing",
]
ALIAS_COLUMNS = ["log10_pbi_dist", "distrito_label", "PROVINCIAS"]
QA_COLUMNS = [*T1_SOURCES, *FLAG_COLUMNS, *ALIAS_COLUMNS]
NUMERIC_T1_COLUMNS = [
    "mayor_exp_years_t1", "mayor_edu_years_t1", "mayor_age_t1",
    "mayor_den_sen_t1", "mayor_prof_t1", "mayor_gen_t1", "mayor_univ_t1",
]
ORIGINAL_PANEL_COLUMNS = [
    "DEPARTAMENTOS", "PROVINICIAS", "DISTRITOS", "GESTIÓN", "ID_GES", "anio",
    "EPGP", "EPGP_DICO", "Condición", "Logit_EPGP", "GES", "Gestión", "UNIV",
    "Universidad", "INST", "Instituto", "A_EDUF", "Nivel_Instrucción", "DEN_SEN",
    "Denuncias", "GEN", "Género", "PROF", "Profesión", "ZON", "Zona", "REG",
    "Región", "A_EXFP", "Experiencia", "EDAD", "Etario", "IDH_DIST", "PBI_DIST",
    "Logit_PBI_DIST", "depto_norm", "prov_norm", "dist_norm", "dist_id",
    "ubigeo_inei", "eleccion", "term_year", "margin_of_victory", "votos_1ro",
    "votos_2do", "partido_1ro", "partido_2do", "mayor_id", "mayor_partido",
    "onpe_jne_match", "onpe_jne_status", "personal_total", "personal_directivos",
    "personal_profesional", "personal_tecnico", "personal_locacion_servicios",
    "personal_planilla_homogeneo", "pia_total_nom", "pim_total_nom",
    "certificado_total_nom", "comprometido_total_nom", "devengado_total_nom",
    "girado_total_nom", "pia_corriente_nom", "pim_corriente_nom",
    "devengado_corriente_nom", "pia_capital_nom", "pim_capital_nom",
    "devengado_capital_nom", "pim_canon_nom", "devengado_canon_nom",
    "pim_foncomun_nom", "devengado_foncomun_nom", "pim_ro_nom", "devengado_ro_nom",
    "pim_rdr_nom", "devengado_rdr_nom", "exec_rate_capital", "pia_total_real",
    "pim_total_real", "devengado_total_real", "pia_capital_real", "pim_capital_real",
    "devengado_capital_real", "pim_canon_real", "devengado_canon_real",
    "pim_foncomun_real", "devengado_foncomun_real", "pim_ro_real", "devengado_ro_real",
    "pim_rdr_real", "devengado_rdr_real", "pim_to_pia_capital", "exec_rate_total",
    "log_pia_capital_real", "log_pim_capital_real", "log_devengado_capital_real",
    "log_pim_to_pia_capital",
]


def _max_error(left: pd.Series, right: pd.Series) -> float:
    left_values = pd.to_numeric(left, errors="coerce")
    error = (left_values - right).abs().to_numpy()
    if not (left_values.isna().to_numpy() == right.isna().to_numpy()).all():
        return float("inf")
    return float(np.nanmax(error)) if np.isfinite(error).any() else 0.0


def _difference_jump(panel: pd.DataFrame, column: str) -> pd.Series:
    difference = panel.groupby(MANDATE_KEYS, sort=False)[column].diff()
    # A missing adjacent value is not evidence of a numeric jump.
    return difference.notna() & difference.ne(1)


def _changed_from_t1(panel: pd.DataFrame, column: str) -> pd.Series:
    term_year = pd.to_numeric(panel["term_year"], errors="raise")
    first = panel.loc[term_year.eq(1), [*MANDATE_KEYS, column]].drop_duplicates(
        MANDATE_KEYS
    ).set_index(MANDATE_KEYS)[column]
    index = pd.MultiIndex.from_frame(panel[MANDATE_KEYS])
    expected = pd.Series(first.reindex(index).array, index=panel.index)
    return panel[column].ne(expected)


def add_qa_columns(panel: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with 20 QA columns; all input columns remain unchanged."""
    out = panel.copy(deep=True)
    collisions = set(QA_COLUMNS).intersection(out.columns)
    if collisions:
        raise ValueError(f"Las columnas QA ya existen: {sorted(collisions)}")
    required = {
        *MANDATE_KEYS, "term_year", *T1_SOURCES.values(), "ZON",
        "girado_total_nom", "devengado_total_nom", "personal_planilla_homogeneo",
        "Logit_PBI_DIST", "PBI_DIST", "DISTRITOS", "PROVINICIAS",
    }
    missing = sorted(required.difference(out.columns))
    if missing:
        raise ValueError(f"Faltan columnas para QA: {missing}")

    term_year = pd.to_numeric(out["term_year"], errors="raise")
    first_mask = term_year.eq(1)
    first = out.loc[first_mask]
    if first.duplicated(MANDATE_KEYS).any():
        raise ValueError("Hay más de una fila term_year == 1 por distrito-elección")
    expected_keys = pd.MultiIndex.from_frame(out[MANDATE_KEYS].drop_duplicates())
    first_keys = pd.MultiIndex.from_frame(first[MANDATE_KEYS])
    if len(first_keys) != len(expected_keys) or not expected_keys.isin(first_keys).all():
        raise ValueError("Falta term_year == 1 para al menos una clave distrito-elección")

    first_indexed = first.set_index(MANDATE_KEYS)
    row_keys = pd.MultiIndex.from_frame(out[MANDATE_KEYS])
    for target, source in T1_SOURCES.items():
        values = first_indexed[source].reindex(row_keys)
        if target == "mayor_exp_cat_t1":
            values = values.astype("string").replace({"baja": "Baja"})
        out[target] = values.array
    if out[list(T1_SOURCES)].isna().any().any():
        raise ValueError("Las columnas *_t1 deben tener cero nulos")
    if (out[NUMERIC_T1_COLUMNS].apply(pd.to_numeric, errors="raise") < 0).any().any():
        raise ValueError("Las columnas numéricas *_t1 deben tener cero negativos")

    out["flag_exfp_neg_or_jump"] = (
        out["A_EXFP"].lt(0) | _difference_jump(out, "A_EXFP")
    )
    out["flag_exfp_missing_post_t1"] = term_year.ge(2) & out["A_EXFP"].isna()
    out["flag_edad_jump"] = _difference_jump(out, "EDAD")
    out["flag_eduf_change"] = _changed_from_t1(out, "A_EDUF")
    out["flag_univ_prof_change"] = (
        _changed_from_t1(out, "UNIV") | _changed_from_t1(out, "PROF")
    )
    out["flag_zon_change"] = _changed_from_t1(out, "ZON")
    # Eight exact > comparisons occur, but two are floating-point representation
    # artefacts (about 1.86e-09). The tolerance selects the six substantive rows.
    out["flag_girado_gt_devengado"] = out["girado_total_nom"].gt(
        out["devengado_total_nom"] + 1e-6
    )
    out["flag_renamu_missing"] = out["personal_planilla_homogeneo"].isna()

    error = _max_error(out["Logit_PBI_DIST"], np.log10(out["PBI_DIST"]))
    if error >= 1e-12:
        raise ValueError(f"Logit_PBI_DIST no coincide con log10(PBI_DIST): {error}")
    out["log10_pbi_dist"] = out["Logit_PBI_DIST"].copy()
    out["distrito_label"] = out["DISTRITOS"].astype("string").str.replace("_", " ", regex=False)
    out["PROVINCIAS"] = out["PROVINICIAS"].copy()

    assert out[FLAG_COLUMNS].notna().all().all()
    assert out[FLAG_COLUMNS].map(lambda value: isinstance(value, (bool, np.bool_))).all().all()
    assert out.columns[-len(QA_COLUMNS):].tolist() == QA_COLUMNS
    return out
