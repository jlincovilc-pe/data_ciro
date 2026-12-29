# Piloto RDD `incumbent_party`: validez técnica del pipeline vs ausencia de resultados de experiencia

**Etiqueta del piloto: `PILOT_STRESS_TEST`.** Mide **continuidad partidaria** del partido
que ganó el distrito en la elección anterior (tratamiento `incumbent_party`: partido que
ocupa el poder local). **No** mide experiencia del alcalde: esa variable no está disponible.

## 1. Estado de los datos de entrada

- **Elecciones utilizables (close elections)**: 659/3321 distritos del panel ONPE con
  `margin_of_victory <= 0.05` (2014: 361; 2018: 370 — columnas `n_le_0_05` de
  `rdd_margin_summary.csv`).
- **Mismatch ONPE–JNE**: 7 casos (3 en 2014, 4 en 2018) en
  `reports/onpe_jne_winner_mismatches.csv`; se reportan pero no bloquean el piloto.
- **Variables de experiencia/educación**: `exp_winner`, `exp_runnerup`, `edu_winner`,
  `edu_runnerup` y `running_var` tienen **0 non-null** en `onpe_district_margins.parquet`.
  Faltan los CVs del JNE (no hay fuente machine-readable accesible; ver
  `reports/jne_cv_status.md`).
- El estimador corrió con **exit 0** sobre `incumbent_party`; los modos
  `experience_binary` / `experience_continuous` están implementados en
  `src/06_rdd_analysis.py` y **listos**, pero quedan bloqueados hasta poblar
  `exp_winner`/`exp_runnerup` (el script devuelve `NO_DISPONIBLE` mientras los CVs sean NaN).

## 2. Validez técnica del pipeline (sí verificable con datos actuales)

### Densidad del running variable

| elección | muestra | n | estadístico | p | bw izq. | bw der. |
|---|---|---:|---:|---:|---:|---:|
| 2014 | all | 394 | 0.361329 | 0.717853 | 0.110296 | 0.126745 |
| 2018 | all | 265 | -0.814223 | 0.415517 | 0.175855 | 0.186866 |
| pooled | all | 659 | -0.640584 | 0.521793 | 0.164814 | 0.125130 |

Sin evidencia de manipulación en ningún año. El test no cambia al excluir los
`mismatch` (`exclude_mismatch` da idénticos n, estadístico y p en las tres filas).
El running variable del piloto es la continuidad del partido (firmada).

### Balance de covariables pre-elección

- `pre_level`: 45 covariables por elección; **0** con p<0.05 en 2014 y pooled; **6** en 2018
  (`pre_pim_ro_real` p=0.000641, `pre_pim_ro_nom` p=0.000688, `pre_devengado_ro_nom`
  p=0.004876, `pre_devengado_ro_real` p=0.005029, `pre_pim_to_pia_capital` p=0.023215,
  `pre_exec_rate_total` p=0.041365), consistente con desbalance en el anillo estrecho 2018
  y no en 2014.
- `trend_delta`: 0 significativas (<0.05) en ninguna elección (2014: 4, 2018: 5, pooled: 9
  deltas estimados).
- `missing_renamu_2022` fue añadido al balance como covariable de no-respuesta:
  2018 p=0.521892 (estimate -0.063163, se 0.108039, n=265) y pooled p=0.569398
  (estimate -0.062283, se 0.119218, n=265); no significativo
  (`validity_covariate_balance.csv`, `measure=renamu_2022_nonresponse`). No es filtro de
  muestra: la muestra de outcomes MEF nunca depende de `personal_*` ni de
  `missing_renamu_2022` (guard `RENAMU_ATTENTION_2022_FLAG = True` en
  `src/06_rdd_analysis.py`).

Esto documenta cómo de creíble es el diseño RD del **piloto de continuidad partidaria** y
señala dónde mirar (covariables fiscales RO en 2018) al interpretar cualquier resultado;
no es evidencia sobre experiencia del alcalde.

## 3. Estimaciones del piloto (promedio del mandato, `mandate_mean`)

| outcome | estimate | se | p | ci_low | ci_high | n |
|---|---:|---:|---:|---:|---:|---:|
| `exec_rate_capital` | -0.0060848 | 0.0324788 | 0.696258 | -0.0763361 | 0.0509782 | 658 |
| `log_devengado_capital_real` | -0.0283084 | 0.320864 | 0.871454 | -0.576962 | 0.680800 | 658 |
| `log_pim_capital_real` | -0.00072357 | 0.337445 | 0.776579 | -0.565620 | 0.757140 | 658 |
| `pim_to_pia_capital` | 4.42793 | 3.24312 | 0.0937929 | -0.921835 | 11.791 | 658 |
| `exec_rate_total` | -0.00463124 | 0.025156 | 0.744602 | -0.0574998 | 0.0411099 | 658 |
| `personal_planilla_homogeneo` | 18.6199 | 19.801 | 0.373781 | -21.198 | 56.4205 | 658 |
| `personal_locacion_servicios` | -3.82024 | 7.06042 | 0.78244 | -15.7878 | 11.8885 | 393 |

Ningún outcome del promedio del mandato es significativo al 5 %; el único p<0.10 es
`pim_to_pia_capital` (p=0.0938, IC cruza 0). Son estimaciones **PILOT_STRESS_TEST** de
continuidad partidaria.

### Dinámica por año del mandato

`main_term_year.csv` (28 filas = 7 outcomes × 4 `term_year`) desagrega el efecto por año
del mandato. Del total de 28 estimaciones, **una** es significativa al 5 %:
`pim_to_pia_capital` en term_year 1 (estimate 8.201457, p=0.034205). El resto no lo es;
p. ej. `exec_rate_capital`: term_year 1 +0.0159058 (p=0.9001), 2 +0.0111029 (p=0.9593),
3 -0.034350 (p=0.6209), 4 -0.0183242 (p=0.6295).

### Mecanismos y robustez

- `mechanisms.csv` (42 filas): particiona por `election` 2014/2018 y por cortes de
  capacidad (`pre_personal_planilla_homogeneo` low/high, `pre_share_profesional_directivo`
  low/high). 1 fila `ERROR` (muestra o soporte insuficiente):
  `personal_locacion_servicios` en `election` 2018.
- `robustness.csv` (63 filas): variantes de bandwidth (`0.5/1.5 h_mse`, `h_mse_p2`,
  `fixed_0.05`), `exclude_mismatch`, placebos ±0.03 y `exclude_2022`; 0 filas `ERROR`.
  De las 63 estimaciones, **una** es significativa al 5 %:
  `personal_planilla_homogeneo` con `fixed_0.05_p1` (estimate -11.857372, p=0.041442,
  n=131); el resto mantiene p>0.05. La sensibilidad temporal `exclude_2022_p1`
  (2015–2021 vs 2015–2022) está implementada y documentada en `src/06_rdd_analysis.py`
  y recogida en `reports/rdd_collection_readiness.md`; es una sensibilidad temporal, no
  una exclusión por atrición.
- `capacity_thresholds.csv`: medianas de capacidad (`pre_personal_planilla_homogeneo`
  12/12; `pre_share_profesional_directivo` 0.333333/0.318182 para 2014/2018).
- Figuras: 15 PNG en `reports/figures_2015_2022/incumbent_party/` (binned RD y dynamics).

## 4. Qué falta y qué no se puede concluir

- **No** hay resultados de experiencia del alcalde: `exp_winner`, `exp_runnerup`,
  `edu_winner`, `edu_runnerup` = NaN (0 non-null) y `running_var` firmado requiere los CVs
  JNE. El modo `experience_*` está implementado y se ejecuta en cuanto aparezca
  `data/raw/jne/cv_candidatos_municipales_distrital.xlsx` (esquema en
  `config/jne_cv_schema.md`).
- El piloto acredita que el pipeline RDD (densidad, balance, bandwidths, mecanismos,
  robustez) funciona end-to-end sobre datos reales; **no** es una estimación del efecto de
  la experiencia municipal.
- El running variable del piloto (`incumbent_party`) es continuidad partidaria; no debe
  presentarse como `running_var` de experiencia.
