# Pre-especificación congelada del RDD de experiencia del alcalde (dashboard municipal Perú 2015–2022)

**Estado: CONGELADA antes de ver ningún dato del 2.º puesto (runner-up).** La fecha de
congelamiento es anterior a la existencia de `exp_runnerup` en el panel: en
`data/interim/onpe_district_margins.parquet` las columnas `exp_winner`, `exp_runnerup`,
`edu_winner`, `edu_runnerup` y `running_var` tienen **0 non-null** (verificado al cerrar
esta etapa). **Ningún análisis se ha ejecutado todavía con CVs del 2.º puesto**, y por
tanto ninguna cifra de esta pre-especificación proviene de correr el estimador sobre
experiencia.

El único piloto corrido hasta ahora es `incumbent_party`, etiquetado
**`PILOT_STRESS_TEST`**: mide **continuidad partidaria** (partido que ganó en el distrito
en la elección anterior), **no** la experiencia del alcalde (ver
`reports/rdd_pilot_summary.md`). Sus resultados son validez técnica del pipeline, no
resultados de tratamiento de experiencia.

Datos de esta pre-especificación: `reports/tables_2015_2022/incumbent_party/validity_covariate_balance.csv`,
`data/interim/rdd_collection/calibration_sample_30_winners.csv`,
`reports/epgp_winner_cv_audit.csv`, `reports/jne_cv_status.md`,
`reports/rdd_robustness_versions.md`, `config/jne_cv_schema.md`.

---

## 1. Tratamiento y variable de corte

### 1.1 Especificación principal: `experience_binary` (mixtas)

En elecciones con **más de un candidato con experiencia previa** y con un **corte limpio**
por margen (elecciones mixtas), el tratamiento se define con el margen firmado por la
comparación de experiencia del ganador vs el 2.º:

```
score_i = +margin_of_victory  si gana el candidato con experiencia previa (exp_winner > exp_runnerup)
score_i = -margin_of_victory  si pierde el candidato con experiencia previa (exp_winner < exp_runnerup)
score_i = NaN                 si empate o exp_winner/exp_runnerup faltante
```

Esta es **exactamente** `compute_running_var` de `src/03_electoral_rdd.py`
(documentación en `config/jne_cv_schema.md`). El tratamiento binario implícito es
determinista en el corte: `treated = (running_var > 0)`; no se recodifica el lado del
corte ni se inventan categorías de experiencia.

- **Corte** `c = 0`.
- `margin_of_victory = (votos_1ro - votos_2do) / (votos_1ro + votos_2do)` (ONPE), tomado
de `data/interim/onpe_district_margins.parquet`.

### 1.2 Secundario: `experience_continuous`

Usa la misma `compute_running_var` (mismo `score_i` firmado); la única diferencia es la
leitura del tratamiento sin colapsar a binario. Se mantiene como **secundario** para no
convertir la especificación principal en una mezcla de dos definiciones.

### 1.3 Rasgo correlacionado

Se prueba el **rasgo correlacionado `educación`** (`A_EDUF`, años de educación formal del
ganador) con el mismo estimador y la misma ventana. Es un chequeo de que el efecto de
experiencia no sea capturado por la educación del ganador; no es un outcome del
mandato.

---

## 2. Outcomes

### 2.1 Primarios (MEF)

| outcome | definición |
|---|---|
| `exec_rate_capital` | tasa de ejecución de capital |
| `log_devengado_capital_real` | log del devengado de capital real (solo `x > 0`; `x <= 0` ⇒ NaN) |
| `log_pim_capital_real` | log del PIM de capital real |
| `pim_to_pia_capital` | `pim_capital / pia_capital` |

### 2.2 Secundarios (RENAMU)

| outcome | ventana |
|---|---|
| `personal_planilla_homogeneo` | 2015–2018 (encuesta 2015–2019) |
| `personal_locacion_servicios` | 2015–2018 (encuesta 2015–2019; 2020+ es NaN) |
| `missing_renamu_2022` | 2022 (indicador de no-respuesta) |

`missing_renamu_2022` se añadió al balance de covariables (2018 p=0.52, pooled p=0.57);
se incluye aquí como outcome secundario de atrición, **no** como filtro de muestra (guard
`RENAMU_ATTENTION_2022_FLAG = True` en `src/06_rdd_analysis.py`: la muestra de outcomes
MEF nunca depende de `personal_*` ni de `missing_renamu_2022`).

---

## 3. Heterogeneidades pre-definidas

1. **2014 vs 2018**: en 2018 no hay reelección personal (ningún alcalde distrital gana
   2014 y 2018 en el mismo distrito; `reelected` = 0 casos, ver `reports/jne_cv_status.md`).
2. **Capacidad RENAMU pre-elección**: mediana baja vs alta de
   `pre_personal_planilla_homogeneo` (12/12 en 2014 y 2018) y
   `pre_share_profesional_directivo` (0.333333/0.318182), según
   `reports/tables_2015_2022/incumbent_party/capacity_thresholds.csv`.
3. **`term_year` 1–4**: desagregación por año del mandato (misma rejilla que
   `main_term_year.csv`).

Ninguna de estas particiones se elige tras ver el signo del resultado.

---

## 4. Regla de decisión EPGP vs JNE (CVs)

`data/interim/rdd_collection/calibration_sample_30_winners.csv` tiene 30 ganadores
(15 de 2014 y 15 de 2018; 5 por tercil de margen; semilla fija **20261223**; columnas
manuales vacías: `jne_exp_winner_manual`, `jne_edu_winner_manual`, `jne_djhv_url`,
`concordancia_epgp_jne`).

Regla congelada, evaluada **solo** sobre esa muestra de calibración:

- Si la concordancia (`concordancia_epgp_jne`) es **< 90 %**, se extrae la **DJHV de
  ambos candidatos (1.º y 2.º)** desde el JNE y **no se mezclan fuentes**: la columna
  EPGP no se rellena con JNE (ni al revés) en ninguna fila.
- Si es ≥ 90 %, se usa EPGP para el ganador y se mantiene JNE como fuente de
  contraste, sin mezclar filas dentro de un distrito.

Regla de diligenciamiento (ya fijada en `data/interim/rdd_collection/README.md`): DNI de
la DJHV debe coincidir con `mayor_id`; no se sustituye por similitud de nombres; ausencia
de información no se convierte en cero; igualdad numérica solo tras regla de redondeo
documentada.

El propósito de esta regla es que la decisión de fuente quede **fijada antes** de ver los
CVs del 2.º puesto, no después.

---

## 5. Robustez fija

Rejilla cerrada de robustez para los outcomes primarios y secundarios:

| variante | valor |
|---|---|
| bandwidth | `0.5 h_MSE` |
| bandwidth | `h_MSE` (seleccionado por CCT) |
| bandwidth | `1.5 h_MSE` |
| ventana alternativa | `±0.05` fija |
| polinomio | `p = 1` |
| polinomio | `p = 2` |
| limpieza de muestra | excluir los 7 `onpe_jne_status == 'mismatch'` |
| placebos de corte | `c = -0.03` y `c = +0.03` (bandwidth MSE propia) |
| RENAMU 2022 | sensibilidad `exclude_2022_p1`: 2015–2021 vs 2015–2022 |

Cada placebo usa su propio selector MSE; no se impone un cero forzado. Los placebo no
implican efecto a ±0.03 por construcción (son falsificación empírica).

---

## 6. Inferencia

- **Errores estándar agrupados por `ubigeo_inei`** en las especificaciones multi-año
  (`vce='cr1'` vía `rdrobust`, cluster por distrito).
- Sin clustering en las estimaciones de una sola elección (2014 y 2018,
  `vce='nn'`), consistente con el balance del piloto.
- **Kernel triangular**.
- **Bandwidth `h_MSE`** de **Calonico–Cattaneo–Titiunik** (`rdrobust`, `bwselect='mserd'`).

---

## 7. Nota de versión `rdrobust`

Instalada y usada por `src/06_rdd_analysis.py`: **`rdrobust 2.0.0`** (PyPI ofrece
2.1.4 al corte 2026-12-23; ver `reports/rdd_robustness_versions.md`). Decisión: **no
actualizar** en esta etapa. No se afirma equivalencia numérica entre 2.0.0 y 2.1.4 ni se
ejecutó comparación entre versiones; cualquier actualización futura debe registrarse
aparte y regenerar pruebas y reportes.

---

## 8. Qué NO afirma esta pre-especificación

- No afirma que el RDD de experiencia esté estimado: los CVs del 2.º puesto no existen
  aún y `running_var` de experiencia está vacío.
- No reutiliza las cifras del piloto `incumbent_party` como si fueran de experiencia.
- No cambia la decisión de fuente (EPGP vs JNE) ni las variantes de robustez tras ver
  resultados.

---

*Este archivo se estampa como previo a la recolección de CVs del 2.º puesto. Cualquier
cambio posterior requiere registrar fecha y motivo y volver a justificar la rejilla.*

---

## Amendment (pre-data, runner-up CVs = 0 non-null) — 2026-12-24

Se registra antes de recolectar o ver CV del 2.º puesto (`exp_winner`,
`exp_runnerup`, `edu_winner`, `edu_runnerup`, `running_var` siguen con 0
non-null en `onpe_district_margins.parquet`). Motivo: los extremos de PIA
mínimo documentados en `pim_to_pia_capital` (máximo 2.919,46x en el panel
2015–2022 y 497,99x en `pre_pim_to_pia_capital`) hacen que el ratio crudo sea
sensible a unos pocos distritos con PIA diminuto, como se verificó en la
revisión previa a la recolección.

- **Métrica principal de revisión presupuestal:**
  `log_pim_to_pia_capital = ln(pim_capital_real) - ln(pia_capital_real)`, NaN si
  `pim_capital_real <= 0` o `pia_capital_real <= 0`. Se define también como
  covariable pre-elección (`pre_log_pim_to_pia_capital`) en
  `data/interim/rdd_pre_treatment_covariates.parquet`. Sustituye a
  `pim_to_pia_capital` en la lista de outcomes primarios del bloque 2.
- **Robustez (no principal):** `pim_to_pia_capital` crudo y
  `pim_to_pia_capital` winsorizado al percentil 99 (el winsor se aplica antes
  de estimar y se reporta con la misma rejilla de bandas y polinomios del
  bloque 7, documentando cuántas observaciones se recortan).
- No se cambia ninguna otra parte de la pre-especificación (tratamientos,
  heterogeneidades, regla EPGP-vs-JNE, versión `rdrobust 2.0.0`).

*Fin del amendment. Fechado 2026-12-24, previo a la recolección manual de
`data/interim/rdd_collection/calibration_sample_30_winners.csv`.*
