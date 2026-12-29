# Auditoría Fase 4B — estado de fuentes, logs, atrición y cobertura

Cifras copiadas de los archivos reales del repo: `reports/mef_anomalies.csv`,
`reports/master_panel_audit.md`, `reports/renamu_2022_attrition.csv`,
`reports/epgp_winner_cv_audit.csv` y `mef_fiscal_panel.parquet` /
`master_panel.parquet`. No se añaden estimaciones nuevas.

## 1. Estado de RO y RDR (definición estricta fuente AND rubro)

| serie | definición | n celdas | negativos | `devengado <= pim` | `PIM > 0` |
|---|---|---:|---:|---:|---:|
| RO | `FUENTE_FINANCIAMIENTO == '00' AND RUBRO == '1'` | 28275 | 0 | 28275/28275 | 28032 |
| RDR | `FUENTE_FINANCIAMIENTO == '09' AND RUBRO == '2'` | 28275 | 0 | 28275/28275 | 27914 |

`mef_fiscal_panel.parquet`: **28275 filas, 23 columnas** (2012–2026). La definición
sustituye al anterior `RO` por fuente **o** rubro, que mezclaba conceptos; ahora exige
ambos componentes de la misma fila.

## 2. Logs y ceros de las variables de capital

`log(x)` para `x > 0`; `x <= 0` o ausente queda `NaN` (no se convierten en `log = 0` ni se
usa `log1p`). Porcentaje de ceros sobre las 13.136 filas de `master_panel`:

| variable original | n_cero | pct_ceros | n_no_positivo_o_nan | n_log_valido |
|---|---:|---:|---:|---:|
| `pia_capital_real` | 5 | 0.038063 | 5 | 13131 |
| `pim_capital_real` | 0 | 0.000000 | 0 | 13136 |
| `devengado_capital_real` | 0 | 0.000000 | 0 | 13136 |

## 3. Deltas pre-elección (cobertura)

Diferencias de extremos que exigen ambos valores observados; sin imputación RENAMU.

| elección | delta | n_válido | pct_válido |
|---|---|---:|---:|
| 2014 | `delta_2012_2014_exec_rate_capital` | 1838 | 98.079 |
| 2014 | `delta_2012_2014_log_pim_capital_real` | 1838 | 98.079 |
| 2014 | `delta_2012_2014_log_devengado_capital_real` | 1837 | 98.026 |
| 2014 | `delta_2012_2014_pim_rdr_real` | 1874 | 100.000 |
| 2018 | `delta_2015_2018_exec_rate_capital` | 1853 | 97.990 |
| 2018 | `delta_2015_2018_log_pim_capital_real` | 1853 | 97.990 |
| 2018 | `delta_2015_2018_log_devengado_capital_real` | 1853 | 97.990 |
| 2018 | `delta_2015_2018_pim_rdr_real` | 1872 | 98.995 |
| 2018 | `delta_2014_2018_personal_planilla_homogeneo` | 1842 | 97.409 |

## 4. Atrición RENAMU 2022

RENAMU 2022 (`anio_referencia`, encuesta 2023): **79/1642** distritos sin
`personal_planilla_homogeneo` (**4.8112 %**). En Lima, **35/160 (21.8750 %)**; es el
mayor pct departamental y concentra la no-respuesta.

Mann–Whitney bilateral (79 vs observados):

| variable | n_missing | n_con_dato | media_missing | media_con_dato | diferencia | p |
|---|---:|---:|---:|---:|---:|---:|
| `margin_of_victory` | 79 | 1559 | 0.144568966 | 0.145572247 | -0.001003280 | 0.921920728 |
| `log_pim_capital_real` | 79 | 1563 | 14.523592258 | 15.562292066 | -1.038699808 | 5.529033705e-13 |
| `exec_rate_capital` | 79 | 1563 | 0.745575129 | 0.708746021 | +0.036829108 | 0.083945236 |

La atrición **no** se asocia al margen electoral, pero sí al nivel de PIM capital y
apunta a ejecución; se conserva como no-respuesta genuina (diagnóstico, no prueba de
aleatoriedad).

## 5. Cobertura experiencia/educación de ganadores EPGP para el anillo RDD

`epgp_winner_cv_audit.csv` (361 + 361 distritos Gate 0):

- `n_close_onpe`: 361 (2014), 370 (2018). `n_close_gate0`: 361 y 361; `n_fuera_gate0`: 0 y 9.
- `mayor_id` (DNI JNE): 360/361 (99.7230 %) en 2014, 359/361 (99.4460 %) en 2018,
  pooled 719/722 (99.5845 %). Coincidencia de partido entre quienes tienen `mayor_id`:
  359/360 (99.7222 %) en 2014, 355/359 (98.8858 %) en 2018 y 714/719 (99.3046 %) pooled.
- Las ocho covariables de ganador —`A_EXFP`, `A_EDUF`, `EDAD`, `DEN_SEN`, `GEN`, `PROF`,
  `Experiencia`, `Nivel_Instrucción`— están al **100 %** en los 361 + 361 distritos con
  `|margen| <= 0.05` (722/722 pooled).
- Gate 0 no tiene DNI: la coincidencia EPGP–JNE es de partido del ganador, no de
  identidad persona-a-persona.
- Para el anillo (RDD) estas columnas son de **ganador** a nivel de distrito, no del par
  ganador/2.º; la variable de corte de experiencia (`running_var` firmado) requiere CVs JNE
  y sigue NaN (ver `reports/rdd_pilot_summary.md`).
