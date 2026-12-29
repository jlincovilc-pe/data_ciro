# Readiness de la colección RDD (lotes de candidatos y CVs del 2.º puesto)

Documento de estado previo a estimar cualquier efecto de experiencia del alcalde. Todo lo
que sigue se copia de los archivos reales del repo; no hay cifras inventadas.

## 1. Lotes existentes en `data/interim/rdd_collection/`

| archivo | filas | contenido |
|---|---:|---|
| `targets_lote1_bw05.csv` | 722 | ganadores con `|margen| <= 0.05`; 361 de 2014 + 361 de 2018 |
| `targets_lote2_bw05_10.csv` | 679 | `0.05 < |margen| <= 0.10`; 673 `in_gate0=True` y 6 solo ONPE |
| `calibration_sample_30_winners.csv` | 30 | muestra de calibración EPGP–JNE: 15/15, 5 por tercil de margen, semilla 20261223 |
| `README.md` | — | protocolo de lotes y diligenciamiento manual |

- Lote 1 = 361 (2014) + 361 (2018) = **722** ganadores con `|margen| <= 0.05`; coincide el
  `epgp_winner_cv_audit.csv` (`n_close_gate0` 361/361).
- Lote 2 = **679** filas ONPE, **673** `in_gate0` + **6** fuera de Gate 0 (solo ONPE).
- **Sin intersección** lote 1 ∩ lote 2 (verificada por el exportador,
  `src/export_rdd_collection.py`).
- Muestra de calibración: 30 ganadores (15 de 2014, 15 de 2018), 5 por tercil de margen y
  elección, semilla fija **20261223**, con columnas manuales vacías
  (`jne_exp_winner_manual`, `jne_edu_winner_manual`, `jne_djhv_url`, `concordancia_epgp_jne`).

## 2. Qué falta

- **CVs del 2.º puesto**: no existen. En `data/interim/onpe_district_margins.parquet` las
  columnas `exp_winner`, `exp_runnerup`, `edu_winner`, `edu_runnerup` y `running_var`
  tienen **0 non-null**. Los CVs de **ganador** (EPGP, 8 columnas) cubren 100 % en el anillo
  (`epgp_winner_cv_audit.csv`), pero **no** hay CVs del runner-up.
- `mayor_id` (DNI JNE) 719/722 (99.58 %) y coincidencia partido 714/719 (99.30 %).
- Falta `data/raw/jne/cv_candidatos_municipales_distrital.xlsx` (esquema en
  `config/jne_cv_schema.md`).

## 3. Conectividad JNE

- `plataformahistorico.jne.gob.pe` responde **HTTP 200** (HTML MVC/AngularJS con módulos
  Autoridades Proclamadas, Buscar Candidato, Hoja de Vida, Infogob, Voto Informado; **sin
  API JSON pública evidente**).
- `plataformaelectoral.jne.gob.pe` responde **HTTP 200** pero con **Incapsula +
  reCAPTCHA Enterprise + Cloudflare Turnstile**.
- **No hay acceso masivo programático confirmado**: solo consulta manual o convenio/dataset
  del JNE. La extracción masiva de DJHV no es viable con la conectividad actual (ver
  `reports/jne_cv_status.md`).

## 4. Decisión de calibración de 30 ganadores

Muestra congelada en `calibration_sample_30_winners.csv`: 30 ganadores, 15/15, 5 por
tercil de margen, semilla 20261223. Regla de decisión fijada en `config/rdd_prespec.md`:
si `concordancia_epgp_jne` < 90 %, se extrae la DJHV de ambos candidatos (1.º y 2.º) y no
se mezclan fuentes. La muestra **no tiene todavía** las columnas manuales diligenciadas.

### Jerarquía definitiva de recolección de CVs

1. **Prioridad 1 (principal): revisión manual dirigida en navegador.** Se parte de la
   muestra de calibración (`calibration_sample_30_winners`, 30 ganadores) y se pasa a
   `targets_lote1_bw05` (**722** distritos) **ordenados desde el empate hacia afuera**
   (`|margen|` ascendente; la plantilla `targets_lote1_bw05_sorted.xlsx` trae
   `priority_rank` 1..722). Lote 2 (`targets_lote2_bw05_10`, 679) solo se abre si `h_MSE`
   queda truncado en `0.05`.
2. **Prioridad 2 (secundaria): respaldos sin esperar SAIP.** Descarga puntual de
   *Autoridades Electas* (INFOgob / Datos Abiertos) para experiencia electa previa y
   correo académico opcional a Héctor Paredes.
3. **Prioridad 3 (terciaria / fuera del camino crítico):** carta formal SAIP al JNE
   (probabilidad baja/nula de entrega completa; no se espera respuesta ni bloquea el
   cronograma).

### Regla práctica al abrir CSV/XLSX con identificadores

Los CSV/XLSX con columnas de UBIGEO y `mayor_id` deben abrirse con esas columnas en modo
**Texto** (6 dígitos con ceros iniciales); de lo contrario Excel/Calc recorta el cero a
la izquierda (p. ej. `050909` o `090719` pasan a 5 dígitos). Las plantillas `.xlsx`
exportadas por `src/check_calibration.py --export-templates` ya traen formato `@` en
`ubigeo_inei`, `ubigeo_onpe` y `mayor_id`.

### Guía breve de llenado manual de la calibración (30 ganadores)

Para cada fila de `calibration_sample_30_winners.csv` (o su `.xlsx`):

1. Verificar que el DNI de la DJHV coincide con `mayor_id`; no sustituirlo por similitud
   de nombres. Guardar la URL exacta en `jne_djhv_url`.
2. Transcribir en `jne_exp_winner_manual` los años de experiencia previa en gestión
   pública declarados en la DJHV; en `jne_edu_winner_manual`, los años de educación
   formal según la misma DJHV. Ausencia de información no se convierte en cero: dejar
   vacío si no es evaluable.
3. Comparar con `A_EXFP` (experiencia pública previa de EPGP) y `A_EDUF` (años de
   educación formal de EPGP). Anotar en `concordancia_epgp_jne`: `CONCORDANTE`,
   `DISCORDANTE_EXPERIENCIA`, `DISCORDANTE_EDUCACION`, `DISCORDANTE_AMBOS` o
   `NO_EVALUABLE`. Igualdad numérica solo tras regla de redondeo documentada; si las
   definiciones difieren, `NO_EVALUABLE`.
4. `python3 src/check_calibration.py` imprime filas completadas vs pendientes y la
   concordancia exacta con el corte congelado `27/30` (`>= 90 %`): si `>= 90 %`,
   recolectar solo 2.º puesto (722 fichas); si `< 90 %`, recolectar 1.º y 2.º puesto
   (1.444 fichas), sin mezclar fuentes.

### Jerarquía definitiva de recolección de CVs

1. **Prioridad 1 (principal): revisión manual dirigida en navegador.** Se parte de la
   muestra de calibración (`calibration_sample_30_winners`, 30 ganadores) y se pasa a
   `targets_lote1_bw05` (**722** distritos) **ordenados desde el empate hacia afuera**
   (`|margen|` ascendente; la plantilla `targets_lote1_bw05_sorted.xlsx` trae
   `priority_rank` 1..722). Lote 2 (`targets_lote2_bw05_10`, 679) solo se abre si `h_MSE`
   queda truncado en `0.05`.
2. **Prioridad 2 (secundaria): respaldos sin esperar SAIP.** Descarga puntual de
   *Autoridades Electas* (INFOgob / Datos Abiertos) para experiencia electa previa y
   correo académico opcional a Héctor Paredes.
3. **Prioridad 3 (terciaria / fuera del camino crítico):** carta formal SAIP al JNE
   (probabilidad baja/nula de entrega completa; no se espera respuesta ni bloquea el
   cronograma).

### Regla práctica al abrir CSV/XLSX con identificadores

Los CSV/XLSX con columnas de UBIGEO y `mayor_id` deben abrirse con esas columnas en modo
**Texto** (6 dígitos con ceros iniciales); de lo contrario Excel/Calc recorta el cero a
la izquierda (p. ej. `050909` o `090719` pasan a 5 dígitos). Las plantillas `.xlsx`
exportadas por `src/check_calibration.py --export-templates` ya traen formato `@` en
`ubigeo_inei`, `ubigeo_onpe` y `mayor_id`.

### Guía breve de llenado manual de la calibración (30 ganadores)

Para cada fila de `calibration_sample_30_winners.csv` (o su `.xlsx`):

1. Verificar que el DNI de la DJHV coincide con `mayor_id`; no sustituirlo por similitud
   de nombres. Guardar la URL exacta en `jne_djhv_url`.
2. Transcribir en `jne_exp_winner_manual` los años de experiencia previa en gestión
   pública declarados en la DJHV; en `jne_edu_winner_manual`, los años de educación
   formal según la misma DJHV. Ausencia de información no se convierte en cero: dejar
   vacío si no es evaluable.
3. Comparar con `A_EXFP` (experiencia pública previa de EPGP) y `A_EDUF` (años de
   educación formal de EPGP). Anotar en `concordancia_epgp_jne`: `CONCORDANTE`,
   `DISCORDANTE_EXPERIENCIA`, `DISCORDANTE_EDUCACION`, `DISCORDANTE_AMBOS` o
   `NO_EVALUABLE`. Igualdad numérica solo tras regla de redondeo documentada; si las
   definiciones difieren, `NO_EVALUABLE`.
4. `python3 src/check_calibration.py` imprime filas completadas vs pendientes y la
   concordancia exacta con el corte congelado `27/30` (`>= 90 %`): si `>= 90 %`,
   recolectar solo 2.º puesto (722 fichas); si `< 90 %`, recolectar 1.º y 2.º puesto
   (1.444 fichas), sin mezclar fuentes.

## 5. Versión de `rdrobust`

- Instalada y usada: **`rdrobust 2.0.0`**; disponible en PyPI al corte 2026-12-23: **2.1.4**.
- Decisión: **no actualizar** en esta etapa (ver `reports/rdd_robustness_versions.md`).

## 6. Balance: las 6 covariables desbalanceadas de 2018

De `reports/tables_2015_2022/incumbent_party/validity_covariate_balance.csv`
(`measure = pre_level`, `election = 2018`, `status = OK`). La tabla tiene 167 filas y 45
covariables `pre_level` OK por elección (46 filas por elección, 1 con `status = ERROR`:
`pre_personal_tecnico` sin soporte); las 6 de abajo son las únicas con p<0.05 en 2018.
`measure=trend_delta` no tiene significativas en ninguna elección (0 en 2014, 2018 y pooled).

| covariable | estimate | se | p | n |
|---|---:|---:|---:|---:|
| `pre_pim_ro_real` | 2.498596e+06 | 870491.276207 | 0.000641 | 265 |
| `pre_pim_ro_nom` | 2.265710e+06 | 794252.021937 | 0.000688 | 265 |
| `pre_devengado_ro_nom` | 1.431373e+06 | 620258.549162 | 0.004876 | 265 |
| `pre_devengado_ro_real` | 1.576298e+06 | 685726.007300 | 0.005029 | 265 |
| `pre_pim_to_pia_capital` | 1.208429e+01 | 6.281698 | 0.023215 | 265 |
| `pre_exec_rate_total` | -7.697160e-02 | 0.045509 | 0.041365 | 265 |

Lectura: las cuatro variables RO (`pre_pim_ro_real`, `pre_pim_ro_nom`, `pre_devengado_ro_nom`,
`pre_devengado_ro_real`) correlacionan r≈0.98–1.00 en la ventana, y las dos restantes son
marginales. Por eso se interpreta como **UNA señal (RO) + 2 marginales**, no como seis
hallazgos independientes. No hay corrección de multiplicidad. En 2014 y pooled no hay
significativas en `pre_level` este bloque (0 en ambos), y en `trend_delta` tampoco en
ninguna elección. Sin clustering por distrito en 2014/2018 (`vce='nn'`); pooled sí
clusteriza.

## 7. `missing_renamu_2022` y sensibilidad temporal

- `missing_renamu_2022` está añadido al balance como covariable de no-respuesta:
  **2018 p=0.521892**, **pooled p=0.569398** (ambos `n=265`; `n_nonresponse=79` en la
  tabla). No es significativo.
- La sensibilidad temporal `exclude_2022_p1` (2015–2021 vs 2015–2022) está implementada en
  `src/06_rdd_analysis.py` y documentada en `reports/rdd_pilot_summary.md` y
  `reports/rdd_robustness_versions.md`.
- Guard `RENAMU_ATTENTION_2022_FLAG = True`, `src/06_rdd_analysis.py`.

## 8. Referencias cruzadas

- `config/rdd_prespec.md` — pre-especificación congelada.
- `reports/rdd_pilot_summary.md` — piloto `incumbent_party` (PILOT_STRESS_TEST).
- `reports/jne_cv_status.md` — conectividad JNE detallada.
- `reports/rdd_robustness_versions.md` — versión de `rdrobust`.
