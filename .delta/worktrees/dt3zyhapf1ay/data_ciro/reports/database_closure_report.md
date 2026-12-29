# Acta de cierre técnico de la base de datos

Cierre de la base municipal Perú 2015–2022. Todas las cifras provienen de los archivos
reales del repositorio; hashes verificados con `sha256sum` y `md5sum`.

## 1. Tablas de la base

| archivo | filas | columnas | clave primaria | SHA-256 |
|---|---:|---:|---|---|
| `data/processed/master_panel.parquet` | 13.136 | 118 | `(ubigeo_inei, anio)` | `f804ef813325317a8e9ab67fc5d08526183e7f7bf98e9fd1a7aedb66676cd888` |
| `data/interim/mef_fiscal_panel.parquet` | 28.275 | 23 | `(ubigeo_inei, anio)` | `312e2f1e4145e3511787c8eb42aaf600fc1e93c924299853aaca08a1d22aa2d5` |
| `data/interim/rdd_pre_treatment_covariates.parquet` | 3.765 | 59 | `(ubigeo_inei, eleccion)` | `25022082146168b534f1313dd76b8b5b55d4a295a0aa298ca39eea7c67ca858d` |
| `data/interim/onpe_district_margins.parquet` | 4.940 | 29 | `(ubigeo_onpe, anio_eleccion)` | `d9c55617484c66048edd05a7a3b5b3802d4ffd345c3c5e9e4cce4a965b15e66e` |

`reports/audit_fase0.json` — MD5 `5b804f82c853b37b211234da04c98915` (sin cambios).

El diccionario completo de las 118 + 23 + 59 + 29 = 229 columnas (significado, tipo,
rangos y reglas de `NaN`) está en `reports/data_dictionary_2015_2022.md`. El panel pasó
de 98 a **118 columnas** en el cierre QA (`src/qa_master_panel.py`): 9 atributos `*_t1`
anclados a `term_year == 1`, 8 banderas booleanas y 3 alias; detalle y conteos en
`reports/master_panel_qa_closure.md` y en el §2.7–§2.9 del diccionario.

`data/processed/master_panel.csv` se regenera con las mismas 118 columnas y el mismo
contenido, con `ubigeo_inei` como texto de 6 dígitos. `data/processed/` está en
`.gitignore`: el parquet y el CSV no se versionan, solo se respaldan a mano.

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
| QA del panel (`src/qa_master_panel.py`: 9 `*_t1`, 8 banderas, 3 alias) | COMPLETO |
| CVs de ganador y 2.º puesto (`exp_winner`/`exp_runnerup`/`edu_winner`/`edu_runnerup`/`running_var`) | PENDIENTE_CARGA_MANUAL (hoy 100 % vacíos; plantillas `calibration_sample_30_winners.csv` y `capture_lote1_bw05.csv`) |
| Calibración 30 ganadores | PENDIENTE_CARGA_MANUAL |
| modo `national_vs_regional` / `experience_*` del RDD | PENDIENTE de la carga manual (el piloto `incumbent_party` es PILOT_STRESS_TEST) |

### 3.1 Hallazgos y correcciones del cierre QA

- **`Logit_PBI_DIST` es `log10(PBI_DIST)`**, no un logit (nombre engañoso de la fuente;
  verificado: `max |Logit_PBI_DIST − log10(PBI_DIST)| = 8,9e-16`). Se añadió el alias
  `log10_pbi_dist` con el mismo valor. `Logit_EPGP` sí es el logit:
  `ln(EPGP / (1 − EPGP))`. Ambos corregidos en `reports/data_dictionary_2015_2022.md`.
- **`personal_locacion_servicios` solo existe en 2015–2018 en el panel** (encuestas
  RENAMU 2015–2019; la encuesta 2020 eliminó el bloque «Servicio de terceros»): 0 nulos
  en 2015–2018 y 100 % nulo en 2019–2022 = **6.568 nulos**.
- **`girado_total_nom > devengado_total_nom`: 6 filas reales** (8 con `>` estricto,
  pero 2 son artefacto de coma flotante, 1,86e-09). Es definición MEF (regularización
  de compromisos previos: PIM=0, CERT=0, COMPROMETIDO_ANUAL=0, GIRADO ≥ COMPROMETIDO >
  DEVENGADO), no bug de suma. `flag_girado_gt_devengado` las marca con tolerancia 1e-6.
- **`personal_directivos + personal_profesional > personal_planilla_homogeneo`:
  2.281 filas** (34,7 %; 342 con `personal_planilla_homogeneo == 0`; 641/533/541/566 en
  2015–2018; mínimo implícito −345; 52 filas con `directivos+profesional >
  personal_total`). Ningún cálculo divide por `personal_planilla_homogeneo`:
  `src/06_rdd_analysis.py` usa `pre_personal_total` con `between(0,1)`.
- **Anomalías EPGP del crudo sin corregir** (`A_EXFP < 0` 6 filas/5 distritos; 37
  distritos de 2018 con `A_EXFP` NaN 2020–2022 = 111 filas; `A_EXFP` diff ≠ +1: 51
  filas/30 mandatos; `EDAD` diff ≠ +1: 69 filas/39 mandatos; etc.). Vienen del Excel
  fuente `data/TESIS_PhD2 - DICOTOMICA.xlsx` (hoja `DATA`); el pipeline no transforma.
  Las 8 banderas `flag_*` las señalan. Detalle en `reports/master_panel_qa_closure.md`.
- **Merma ONPE: 40 mandatos ONPE no están en el panel INEI** (4 en 2014: `030703`,
  `050909`, `160801`, `160803`; 36 en 2018 por distritos nuevos/recodificados). En el
  panel, 3 mandatos de 2018 (`020305`, `101107`, `131005`) quedan con `onpe_jne_status`
  nulo (12 filas) porque sus actas 2018 están 100 % anuladas: sin ONPE, sin estatus.
- **Conciliación ONPE vs panel**: `onpe_district_margins` 4.940 = 1.619 (2010,
  `no_jne_year`) + 1.646 (2014: `match` 1.615, `jne_missing` 28, `mismatch` 3) + 1.675
  (2018: `match` 1.662, `jne_missing` 9, `mismatch` 4). 2014+2018 ONPE = 3.321;
  `master_panel` = 3.284 mandatos = `match` 3.237 + `jne_missing` 37 + `mismatch` 7 +
  3 NaN.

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
de calibración sobre denominador fijo 30 (ver §4.1) y actualiza solo `exp_winner`,
`exp_runnerup`, `edu_winner`, `edu_runnerup` y `running_var` de
`onpe_district_margins.parquet`; `--dry-run` no escribe el parquet.

### 4.1 Regla de decisión de calibración vigente

`src/check_calibration.py` evalúa sobre el **denominador fijo 30** con cuatro conteos:
`concordantes`, `discordantes`, `NO_EVALUABLE` y vacías (celdas sin diligenciar). Dominio
validado de `concordancia_epgp_jne`: vacío, `CONCORDANTE`, `DISCORDANTE_EXPERIENCIA`,
`DISCORDANTE_EDUCACION`, `NO_EVALUABLE`.

- `concordantes >= 27` → **`USAR_EPGP_GANADOR_Y_RECOLECTAR_SOLO_2DO`** (concordancia
  ≥ 90 %; recolectar solo el 2.º puesto, 722 registros).
- `concordantes + NO_EVALUABLE + vacías < 27` → **`NO_MEZCLAR_FUENTES_RECOLECTAR_1RO_Y_2DO`**
  (concordancia < 90 % garantizada; recolectar 1.º y 2.º puesto, 1.444 registros; no
  mezclar fuentes).
- resto → **`PENDIENTE`**.

Ejemplos: 27 concordantes + 3 `NO_EVALUABLE` → `USAR_EPGP`; 25 concordantes + 1
`NO_EVALUABLE` + 4 discordantes → `NO_MEZCLAR`; 26 concordantes + 2 `NO_EVALUABLE` + 2
discordantes → `PENDIENTE`. La regla de la versión anterior (`concordant / evaluated`)
queda reemplazada; `config/rdd_prespec.md` no cambia.


## 5. Referencias

- `reports/calibration_30_coding_guide.md` — guía práctica de calibración (30 ganadores).
- `reports/data_dictionary_2015_2022.md` — diccionario único de las 4 tablas (229
  columnas: 118 + 23 + 59 + 29).
- `reports/master_panel_qa_closure.md` — acta de QA del panel maestro (anomalías,
  20 columnas nuevas y checklist de carga manual).
- `reports/rdd_collection_readiness.md` — readiness de la colección y lotes.
- `reports/handoff_db_2015_2022.md` — acta de traspaso con SHA-256 de las tablas.

---

*Sin afirmaciones fuera del repositorio: no se ejecutó el piloto ni se estimó el RDD de
experiencia en este cierre.*
