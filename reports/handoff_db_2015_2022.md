# Acta de traspaso — base de datos 2015–2022 (cierre de sesión)

Documento de traspaso para retomar directamente en la ingesta de las hojas
manuales (CVs del 2.º puesto). Cifras verificadas en el checkout principal.

## 1. Estado congelado

| elemento | valor |
|---|---|
| commit base | `39b21d8` (`feat: finalize 2015-2022 database schema, TIPO_AGRUPACION, and CV ingestion pipeline`) |
| tag intermedio | `db-2015-2022-closed` — *2015-2022 database closed (pending manual runner-up CVs)* |
| `pytest -q tests` | **50 passed, 2 warnings** |
| `reports/audit_fase0.json` | MD5 `5b804f82c853b37b211234da04c98915` (sin cambios) |
| Python | 3.13.13 |
| paquetes | `rdrobust 2.0.0` (congelado; no actualizar), `rddensity 3.0`, `pandas 2.3.3`, `pyarrow 23.0.1`, `numpy 2.4.2`, `scipy 1.17.0`, `pytest 8.4.2` |

`v1.0-2015-2022` queda **reservado** para después de correr los resultados
reales con CVs completos; no se crea en este cierre.

## 2. Inventario de datos con SHA-256 completo

### 4 tablas `.parquet`

| archivo | filas × cols | bytes | SHA-256 |
|---|---:|---:|---|
| `data/processed/master_panel.parquet` | 13.136 × 118 | 5.780.814 | `f804ef813325317a8e9ab67fc5d08526183e7f7bf98e9fd1a7aedb66676cd888` |
| `data/interim/mef_fiscal_panel.parquet` | 28.275 × 23 | 4.593.153 | `312e2f1e4145e3511787c8eb42aaf600fc1e93c924299853aaca08a1d22aa2d5` |
| `data/interim/rdd_pre_treatment_covariates.parquet` | 3.765 × 59 | 1.561.913 | `25022082146168b534f1313dd76b8b5b55d4a295a0aa298ca39eea7c67ca858d` |
| `data/interim/onpe_district_margins.parquet` | 4.940 × 29 | 276.666 | `d9c55617484c66048edd05a7a3b5b3802d4ffd345c3c5e9e4cce4a965b15e66e` |

El panel maestro pasó de 98 a **118 columnas** en el cierre QA (`src/qa_master_panel.py`:
9 `*_t1`, 8 banderas, 3 alias); ver `reports/master_panel_qa_closure.md`.
`data/processed/master_panel.csv` se regenera con las mismas 118 columnas.

### 4 CSV de `data/interim/rdd_collection/` (leídos con `dtype=str`, UBIGEOs de 6 dígitos)

| archivo | filas × cols | bytes | SHA-256 |
|---|---:|---:|---|
| `calibration_sample_30_winners.csv` | 30 × 19 | 4.734 | `fd4f7ac610ebe53d5730f6daf7423fcb810f895344f1f6f7fdb6c989b6c519a1` |
| `capture_lote1_bw05.csv` | 722 × 20 | 117.949 | `70c668400e46011737b7921d0eda39e37f2fb9f4e60518e2a153613d9b9dff7b` |
| `targets_lote1_bw05.csv` | 722 × 12 | 109.948 | `ed45fe26b8d8c7dffcbf93b4ded35ac44b1011328b97a8c2fd70dd63f71f4175` |
| `targets_lote2_bw05_10.csv` | 679 × 13 | 108.341 | `be0b9b89b03543abef334e8c29b9cb7413de1ec42804a8fc0cd6124737110ca1` |

`capture_lote1_bw05.csv` es la hoja de captura viva del lote 1 (722 casos); se
regenera con `python src/check_calibration.py --export-templates` y vive en
`data/interim/rdd_collection/` (gitignored).

**Nota de respaldo:** `data/interim/` y `data/processed/` están en `.gitignore`.
`git push` respalda código, docs y `config/rdd_prespec.md`, **NO** los `.parquet`
ni los CSV. Si se cambia de máquina hay que copiar aparte: `data/processed/`,
`data/interim/` (incluido `rdd_collection/`) y `data/raw/`.

## 3. Documentos clave de la sesión

- `config/rdd_prespec.md` — pre-registro congelado + enmienda pre-data del
  `log_pim_to_pia_capital` (2026-12-24).
- `reports/data_dictionary_2015_2022.md` — diccionario de las 4 tablas (229 columnas).
- `reports/database_closure_report.md` — acta de cierre técnico de la base.
- `reports/master_panel_qa_closure.md` — acta de QA del panel maestro (anomalías,
  columnas nuevas y checklist de la carga manual).
- `reports/calibration_30_coding_guide.md` — guía práctica de calibración de los 30 ganadores.
- `reports/rdd_collection_readiness.md` — readiness de la colección; SAIP/convenio JNE
  queda como complemento terciario **no bloqueante**.
- `reports/rdd_pilot_summary.md` — piloto `incumbent_party` (etiquetado `PILOT_STRESS_TEST`).

## 4. Secuencia exacta para la próxima sesión

Antes de abrir los CSV en Excel/Calc: **modo Texto** para preservar los ceros
iniciales de `ubigeo_inei` / `ubigeo_onpe` (6 dígitos exactos; p. ej. `060803`).

```bash
python src/check_calibration.py
python src/ingest_rdd_cvs.py --dry-run
python src/ingest_rdd_cvs.py              # o --allow-partial por tandas
python src/06_rdd_analysis.py --mode experience_binary
```

Estado actual de las plantillas: `0/30` calibración, `0/722` captura; ambos
scripts salen con código 0 y `--dry-run` no escribe ningún `.parquet`.

## 5. Pendientes fuera de código (no bloqueantes del cierre)

- Llenar `calibration_sample_30_winners.csv`: `concordantes >= 27` → solo 2.º puesto
  (722 fichas); `concordantes + NO_EVALUABLE + vacías < 27` → 1.º y 2.º puesto (1.444
  fichas), sin mezclar fuentes; resto → `PENDIENTE`. Denominador fijo 30.
- Llenar `capture_lote1_bw05.csv` (722 casos ordenados desde el empate).
- Abrir `targets_lote2_bw05_10.csv` (673 en Gate 0) solo si `h_MSE` en `rdrobust`
  queda pegado a `0.05`.
- Mantener `v1.0-2015-2022` para después de correr los resultados reales con
  CVs completos.

## 6. Prompt de arranque para la próxima sesión

```
Retomamos data_ciro en el tag db-2015-2022-closed (commit 39b21d8, 50 passed,
rdrobust 2.0.0 congelado, reports/audit_fase0.json MD5 5b804f82c853b37b211234da04c98915).
Lee reports/handoff_db_2015_2022.md y reports/calibration_30_coding_guide.md.
Objetivo: llenar data/interim/rdd_collection/calibration_sample_30_winners.csv y
capture_lote1_bw05.csv (abrir en modo Texto, UBIGEO de 6 dígitos), correr
python src/check_calibration.py, python src/ingest_rdd_cvs.py --dry-run y
python src/ingest_rdd_cvs.py; luego python src/06_rdd_analysis.py --mode experience_binary.
No tocar data/raw/*, config/rdd_prespec.md ni reports/audit_fase0.json.
```
