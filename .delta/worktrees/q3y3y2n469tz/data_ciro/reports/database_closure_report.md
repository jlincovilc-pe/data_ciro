# Acta de cierre técnico de la base de datos

Cierre de la base municipal Perú 2015–2022. Todas las cifras provienen de los archivos
reales del repositorio; hashes verificados con `sha256sum` y `md5sum`.

## 1. Tablas de la base

| archivo | filas | columnas | clave primaria | SHA-256 |
|---|---:|---:|---|---|
| `data/processed/master_panel.parquet` | 13.136 | 98 | `(ubigeo_inei, anio)` | `504983dfbc69854e89a6d5e548b16f319a74d225577e6c5683d97a514065795c` |
| `data/interim/mef_fiscal_panel.parquet` | 28.275 | 23 | `(ubigeo_inei, anio)` | `312e2f1e4145e3511787c8eb42aaf600fc1e93c924299853aaca08a1d22aa2d5` |
| `data/interim/rdd_pre_treatment_covariates.parquet` | 3.765 | 59 | `(ubigeo_inei, eleccion)` | `25022082146168b534f1313dd76b8b5b55d4a295a0aa298ca39eea7c67ca858d` |
| `data/interim/onpe_district_margins.parquet` | 4.940 | 29 | `(ubigeo_onpe, anio_eleccion)` | `d9c55617484c66048edd05a7a3b5b3802d4ffd345c3c5e9e4cce4a965b15e66e` |

`reports/audit_fase0.json` — MD5 `5b804f82c853b37b211234da04c98915` (sin cambios).

El diccionario completo de las 98 + 23 + 59 + 29 columnas (significado, tipo, rangos y
reglas de `NaN`) está en `reports/data_dictionary_2015_2022.md`.

## 2. Hallazgo definitivo sobre `data/raw/jne/`

En disco solo existen dos archivos:

- `autoridades_electas_2025.xls` — 39.342 filas.
- `autoridades_electas_2026.xls` — 208 filas.

Ambos son **autoridades electas/proclamadas (ganadores)**. **No existe en disco ningún
registro de candidatos no ganadores (2.º puesto) como personas**, ni hoja de vida,
experiencia o educación de perdedores. Por tanto la ingesta automática no cruzó nada: el
2.º puesto queda **pendiente de carga manual** (ver
`reports/calibration_30_coding_guide.md` y `src/ingest_rdd_cvs.py`).

## 3. Estado de cada módulo

| módulo | estado |
|---|---|
| MEF RO/RDR + reales + ratios + logs | COMPLETO |
| RENAMU (con `personal_planilla_homogeneo`, cobertura 2022 95 % con 79 faltantes genuinos) | COMPLETO |
| ONPE márgenes + `tipo_agrupacion_1ro/2do` | COMPLETO |
| EPGP ganadores (Gate 0) | COMPLETO |
| CVs de ganador y 2.º puesto (`exp_winner`/`exp_runnerup`/`edu_winner`/`edu_runnerup`/`running_var`) | PENDIENTE_CARGA_MANUAL (hoy 100 % vacíos; plantillas `calibration_sample_30_winners.csv` y `capture_lote1_bw05.csv`) |
| Calibración 30 ganadores | PENDIENTE_CARGA_MANUAL |
| modo `national_vs_regional` / `experience_*` del RDD | PENDIENTE de la carga manual (el piloto `incumbent_party` es PILOT_STRESS_TEST) |

El único piloto ejecutado es `incumbent_party`, etiquetado **`PILOT_STRESS_TEST`**: mide
continuidad partidaria, no experiencia del alcalde (ver `reports/rdd_pilot_summary.md`).

## 4. Comandos al terminar la carga manual

Orden de dependencia: primero la calibración de 30 ganadores
(`calibration_sample_30_winners.csv`) fija la concordancia EPGP vs JNE; después se ingiere
la captura de CVs del lote 1 (`capture_lote1_bw05.csv`) y, si aplica, se estima el RDD.

1. `python src/check_calibration.py`
2. `python src/ingest_rdd_cvs.py --dry-run`
3. `python src/ingest_rdd_cvs.py` (o `python src/ingest_rdd_cvs.py --allow-partial`)

Pasos siguientes: `python src/06_rdd_analysis.py --mode experience_binary`.
`src/ingest_rdd_cvs.py` valida las hojas de captura, aplica la regla pre-registrada
de calibración (`>= 27/30` = `>= 90 %`) y actualiza solo `exp_winner`,
`exp_runnerup`, `edu_winner`, `edu_runnerup` y `running_var` de
`onpe_district_margins.parquet`; `--dry-run` no escribe el parquet.

## 5. Referencias

- `reports/calibration_30_coding_guide.md` — guía práctica de calibración (30 ganadores).
- `reports/data_dictionary_2015_2022.md` — diccionario único de las 4 tablas.
- `reports/rdd_collection_readiness.md` — readiness de la colección y lotes.

---

*Sin afirmaciones fuera del repositorio: no se ejecutó el piloto ni se estimó el RDD de
experiencia en este cierre.*
