# Acta de QA del panel maestro — cierre 2015–2022

Documento corto de control del cierre QA de `master_panel`. Todas las cifras se leyeron
del parquet real (`data/processed/master_panel.parquet`) y de los CSV/reportes del
repo; nada se estimó.

## 0. Identidad del artefacto

| elemento | valor |
|---|---|
| archivo | `data/processed/master_panel.parquet` |
| shape | **13.136 × 118** (antes 13.136 × 98) |
| bytes | 5.780.814 |
| SHA-256 | `f804ef813325317a8e9ab67fc5d08526183e7f7bf98e9fd1a7aedb66676cd888` |
| CSV | `data/processed/master_panel.csv` regenerado con las 118 columnas y el mismo contenido (`ubigeo_inei` texto de 6 dígitos) |
| módulo QA | `src/qa_master_panel.py` |

Las 20 columnas nuevas son las 9 ancladas al primer año del mandato (`*_t1`), las 8
banderas booleanas de anomalía (`flag_*`) y los 3 alias (`log10_pbi_dist`,
`distrito_label`, `PROVINCIAS`). Ninguna modifica las columnas originales: las banderas
señalan observaciones y las anomalías de la fuente se conservan sin corregir.

## 1. Anomalías y acción

Acciones: `RESUELTO_CON_T1` (corrección por las columnas ancladas), `FLAGEADO_ORIGEN_CRUDO`
(bandera sobre la fuente original), `CORREGIDO_EN_DOC` (solo documentación) y
`PENDIENTE_CARGA_EXTERNA_JNE` (espera de la carga manual del JNE).

| # | anomalía | ubigeo / conteo | causa (crudo vs pipeline) | acción |
|---|---|---|---|---|
| 1 | `A_EXFP < 0` | 6 filas / 5 distritos: `030415` 2022, `050113` 2022, `080504` 2021–2022, `120606` 2022, `140206` 2022 | crudo EPGP (Excel `TESIS_PhD2 - DICOTOMICA.xlsx`, hoja `DATA`); el pipeline no transforma | `FLAGEADO_ORIGEN_CRUDO` (`flag_exfp_neg_or_jump`; sin clipear) |
| 2 | `A_EXFP` NaN 2020–2022 | 111 filas / 37 distritos de 2018 con `A_EXFP == 0` | crudo EPGP | `FLAGEADO_ORIGEN_CRUDO` (`flag_exfp_missing_post_t1` = 111) |
| 3 | `A_EXFP` diff ≠ +1 | 51 filas / 30 mandatos (incluye los 6 negativos) | crudo EPGP | `FLAGEADO_ORIGEN_CRUDO` (`flag_exfp_neg_or_jump` = 51) |
| 4 | `EDAD` diff ≠ +1 | 69 filas / 39 mandatos; `021604` Quinuabamba 37→58→79→100 | crudo EPGP | `FLAGEADO_ORIGEN_CRUDO` (`flag_edad_jump` = 69) |
| 5 | `A_EDUF` cambia tras t1 | 1 fila (`050902` Belén, 2018: 16→6) | crudo EPGP | `FLAGEADO_ORIGEN_CRUDO` (`flag_eduf_change` = 1) |
| 6 | `UNIV` o `PROF` cambian tras t1 | 26 filas / 10 mandatos; `150609` San_Miguel_de_Acos PROF 6→1→6→6 | crudo EPGP | `FLAGEADO_ORIGEN_CRUDO` (`flag_univ_prof_change` = 26) |
| 7 | `ZON` cambia tras t1 | 7 filas / 3 mandatos | crudo EPGP | `FLAGEADO_ORIGEN_CRUDO` (`flag_zon_change` = 7) |
| 8 | `girado_total_nom > devengado_total_nom` | 6 filas reales: `040411` 2016 (+80), `051011` 2022 (+7.186,67), `060109` 2015 (+2.138.063,22), `200402` 2020 (+465), `210406` 2022 (+2.936), `230104` 2019 (+10) | definición MEF (regularización de compromisos previos: PIM=0, CERT=0, COMPROMETIDO=0, GIRADO ≥ COMPROMETIDO > DEVENGADO), no bug de suma | `FLAGEADO_ORIGEN_CRUDO` (`flag_girado_gt_devengado` = 6, tolerancia 1e-6; con `>` estricto hay 8 filas, 2 son artefactos de coma flotante de 1,86e-09: `021405` 2019 y `090302` 2015) |
| 9 | `personal_locacion_servicios` 100 % NaN en 2019–2022 | 6.568 nulos (1.642 × 4); 0 nulos en 2015–2018 | estructural: la encuesta RENAMU 2020 (que alimenta `anio_referencia` 2019) eliminó el bloque «Servicio de terceros»; encuestas 2015–2019 → años panel 2015–2018 | `CORREGIDO_EN_DOC` (diccionario, guía de calibración y readiness actualizados a «2015–2018 panel / encuestas 2015–2019») |
| 10 | `Logit_PBI_DIST` no es logit | alias `log10_pbi_dist`; `max |Logit_PBI_DIST − log10(PBI_DIST)| = 8,9e-16` | nombre engañoso de la fuente | `CORREGIDO_EN_DOC` (diccionario, acta de cierre); alias añadido |
| 11 | `personal_directivos + personal_profesional > personal_planilla_homogeneo` | 2.281 filas (34,7 %; 641/533/541/566 en 2015–2018; 342 con planilla_homogeneo == 0; mínimo implícito −345; 52 filas con directivos+profesional > personal_total) | cuestionario RENAMU; el pipeline no divide por `personal_planilla_homogeneo` (`06_rdd_analysis.py` usa `pre_personal_total` con `between(0,1)`) | `CORREGIDO_EN_DOC` (documentado en diccionario §6.3.1 y acta de cierre) |
| 12 | Merma ONPE: 40 mandatos ONPE fuera del panel | 4 en 2014 (`030703`, `050909`, `160801`, `160803`) + 36 en 2018 (distritos nuevos/recodificados) | conciliación de ubigeo ONPE↔INEI; sin evidencia de reemplazo/vacancia en `autoridades_electas_2025.xls` | `CORREGIDO_EN_DOC` (conciliación en diccionario §6.3 y acta de cierre) |
| 13 | 3 mandatos de 2018 sin ONPE | `020305` Mirgas, `101107` Pampamarca, `131005` Mollepata → 12 filas con `onpe_jne_status` NaN | actas 2018 100 % anuladas: sin ONPE, sin estatus | `CORREGIDO_EN_DOC` (conciliación); el estatus queda NaN en 2019–2022 |
| 14 | CVs del ganador y 2.º puesto vacíos | `exp_winner`, `exp_runnerup`, `edu_winner`, `edu_runnerup`, `running_var` 100 % NaN (4.940 nulos cada una en `onpe_district_margins`) | no existe registro de candidatos no ganadores en `data/raw/jne/` | `PENDIENTE_CARGA_EXTERNA_JNE` (calibración 30 + captura lote 1) |

Notas:

- Los puntos 1–7 son inconsistencias de la hoja fuente, no del pipeline; `autoridades_electas_2025.xls`
  no registra reemplazo/vacancia para `050902` Belén (050902 INEI ↔ 051102 ONPE, DNI
  28809329; el mandata 2018 es Leoncio Macedonio Flores, DNI 28246130) ni `150609` San
  Miguel de Acos (150609 INEI ↔ 140809 ONPE).
- Las columnas `*_t1` resuelven la definición del **tratamiento**: el atributo del alcalde
  queda fijado a `term_year == 1`, de modo que una edición posterior en la fuente no
  cambia el valor asignado.
- `Logit_EPGP` sí es el logit: `ln(EPGP / (1 − EPGP))` (rango −11,51 a 13,82; 0 nulos).
- Conciliación ONPE↔panel: `onpe_district_margins` 4.940 = 1.619 (2010, `no_jne_year`) +
  1.646 (2014: `match` 1.615, `jne_missing` 28, `mismatch` 3) + 1.675 (2018: `match`
  1.662, `jne_missing` 9, `mismatch` 4). 2014+2018 = 3.321; `master_panel` = 3.284
  mandatos = `match` 3.237 + `jne_missing` 37 + `mismatch` 7 + 3 NaN.

## 2. Columnas nuevas (20) y conteos

### 2.1 Atributos `*_t1` (anclados a `term_year == 1`; 0 nulos, 0 negativos)

| columna | origen | dtype | conteo / rango |
|---|---|---|---|
| `mayor_exp_years_t1` | `A_EXFP` | float64 | rango 0–19; mediana 0; 9.328 filas con 0; 0 nulos |
| `mayor_exp_cat_t1` | `Experiencia` | string | `Sin experiencia` 9.328, `Media` 2.548, `Alta` 1.076, `Baja` 184 (con mayúscula; la fuente trae `baja`) |
| `mayor_edu_years_t1` | `A_EDUF` | int64 | rango 0–27; mediana 14 |
| `mayor_edu_cat_t1` | `Nivel_Instrucción` | object | 7 categorías: Secundaria 4.272, Superior universitaria 3.164, Superior técnica 2.668, Doctor 1.276, Maestro 952, Primaria 684, Sin estudio 120 |
| `mayor_age_t1` | `EDAD` | float64 | rango 21–82; mediana 48 |
| `mayor_den_sen_t1` | `DEN_SEN` | int64 | rango 0–6; mediana 0 |
| `mayor_prof_t1` | `PROF` | int64 | rango 1–6; mediana 5 |
| `mayor_gen_t1` | `GEN` | int64 | 1 = Femenino 476, 2 = Masculino 12.660 |
| `mayor_univ_t1` | `UNIV` | int64 | rango 0–38; mediana 0 |

### 2.2 Banderas (0 nulos en todas)

| bandera | filas `True` | distritos / mandatos | regla |
|---|---:|---:|---|
| `flag_exfp_neg_or_jump` | 51 | 30 mandatos | `A_EXFP < 0` o `diff(A_EXFP) != +1` |
| `flag_exfp_missing_post_t1` | 111 | 37 distritos (37 mandatos) | `term_year >= 2` y `A_EXFP` nulo |
| `flag_edad_jump` | 69 | 39 mandatos | `diff(EDAD) != +1` |
| `flag_eduf_change` | 1 | 1 (`050902` Belén) | `A_EDUF` distinto de t1 |
| `flag_univ_prof_change` | 26 | 10 mandatos | `UNIV` o `PROF` distinto de t1 |
| `flag_zon_change` | 7 | 3 mandatos | `ZON` distinto de t1 |
| `flag_girado_gt_devengado` | 6 | 6 distritos | `girado_total_nom > devengado_total_nom + 1e-6` |
| `flag_renamu_missing` | 81 | 80 distritos (79 en 2022 + 2 en 2019) | `personal_planilla_homogeneo` nulo |

### 2.3 Alias

| columna | regla | verificación |
|---|---|---|
| `log10_pbi_dist` | copia de `Logit_PBI_DIST` | `max |alias − log10(PBI_DIST)| = 8,9e-16`; 0 nulos |
| `distrito_label` | `DISTRITOS` con `_` → espacio | 3.424 filas / 375 distritos con `_`; 1.523 etiquetas únicas; `dist_id` y `DISTRITOS` intactos |
| `PROVINCIAS` | copia de `PROVINICIAS` (doble I) | `PROVINCIAS.equals(PROVINICIAS)` = `True`; 0 nulos |

### 2.4 Nota metodológica: el salto 2015 vs 2019

Sin experiencia previa (`A_EXFP == 0`) en `term_year == 1`: **56,8 %** en 2015 (933/1.642)
→ **85,2 %** en 2019 (1.399/1.642); en el anillo `|margin_of_victory| ≤ 0,05`:
**56,5 %** → **84,5 %** (204/361 → 305/361). No es del pipeline: `reelected` es 0 casos
`True` en `onpe_district_margins` (3.284 `False` + 1.656 nulos de 2010) y el resto de
anomalías viene del Excel fuente. Probable renovación masiva de alcaldes en 2018 y/o
cambio de codificación de la experiencia en la fuente.

**Reportar siempre las estimaciones separadas por elección (2014 y 2018) además del
pooled**, porque la composición de `A_EXFP` cambia entre las dos elecciones.

## 3. Checklist para retomar la carga manual del JNE

Estado actual: `0/30` en calibración y `0/722` en captura; `--dry-run` no escribe ningún
`.parquet`. Antes de abrir los CSV en Excel/Calc: **modo Texto** para `ubigeo_inei` /
`ubigeo_onpe` (6 dígitos; p. ej. `060803`).

- [ ] Abrir `data/interim/rdd_collection/calibration_sample_30_winners.csv` en modo Texto
      (30 filas: 15 de 2014 y 15 de 2018; semilla 20261223).
- [ ] Descargar la DJHV de los 30 ganadores en `plataformahistorico.jne.gob.pe`
      (verificar DNI contra `mayor_id`; guardar la URL exacta en `jne_djhv_url`).
- [ ] Llenar `jne_exp_winner_manual` y `jne_edu_winner_manual` (ausencia de información →
      fila vacía, no 0) y `concordancia_epgp_jne` con el dominio validado: vacío,
      `CONCORDANTE`, `DISCORDANTE_EXPERIENCIA`, `DISCORDANTE_EDUCACION`, `NO_EVALUABLE`.
- [ ] Comando 1: `python src/check_calibration.py` → valida formato/identificadores y
      reporta la decisión sobre **denominador fijo 30**:
      `concordantes >= 27` → `USAR_EPGP_GANADOR_Y_RECOLECTAR_SOLO_2DO`;
      `concordantes + NO_EVALUABLE + vacías < 27` →
      `NO_MEZCLAR_FUENTES_RECOLECTAR_1RO_Y_2DO`; resto → `PENDIENTE`.
- [ ] Llenar `data/interim/rdd_collection/capture_lote1_bw05.csv` (722 casos, lote 1
      `|margen| ≤ 0,05`, ordenados desde el empate) con la DJHV de ambos candidatos o
      solo del 2.º puesto según la decisión.
- [ ] Comando 2: `python src/ingest_rdd_cvs.py --dry-run` (no escribe el parquet).
- [ ] Comando 3: `python src/ingest_rdd_cvs.py` (o `--allow-partial` por tandas);
      actualiza solo `exp_winner`, `exp_runnerup`, `edu_winner`, `edu_runnerup` y
      `running_var` de `onpe_district_margins.parquet`.
- [ ] Comando 4: `python src/06_rdd_analysis.py --mode experience_binary`.
- [ ] Guardar el reporte de salida en `reports/` (no editar el CSV con Python para
      cuadrar la decisión).
- [ ] No tocar `data/raw/*`, `config/rdd_prespec.md` ni `reports/audit_fase0.json`
      (MD5 `5b804f82c853b37b211234da04c98915`).

## 4. Referencias

- `reports/data_dictionary_2015_2022.md` — diccionario de las 4 tablas (229 columnas).
- `reports/database_closure_report.md` — acta de cierre técnico y hashes.
- `reports/calibration_30_coding_guide.md` — guía de llenado manual de los 30 ganadores.
- `reports/rdd_collection_readiness.md` — lotes RDD, CVs del 2.º puesto y calibración.
- `reports/handoff_db_2015_2022.md` — acta de traspaso con SHA-256.
