# Auditoría del panel maestro (Gate 4)

Filas: **13136** (panel base: 13136); columnas: **118** (98 originales + 20 de calidad del
cierre QA: 9 `*_t1`, 8 banderas y 3 alias; ver `reports/master_panel_qa_closure.md`)
Duplicados (ubigeo_inei, anio): **0**

## Cobertura (% non-null) por módulo y año

| módulo | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 |
|---|---|---|---|---|---|---|---|---|
| EPGP | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| RENAMU (personal_total) | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 95% |
| RENAMU (personal_directivos) | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 95% |
| RENAMU (personal_profesional) | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 95% |
| RENAMU (personal_tecnico) | 0% | 0% | 0% | 0% | 100% | 100% | 100% | 95% |
| MEF (pim_total_nom) | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| MEF (devengado_total_nom) | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| MEF (exec_rate_capital) | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| MEF (pim_ro_real) | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| MEF (devengado_ro_real) | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| MEF (pim_rdr_real) | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| MEF (devengado_rdr_real) | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| MEF (pim_to_pia_capital) | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| MEF (exec_rate_total) | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| ONPE (margin_of_victory) | 99% | 99% | 99% | 99% | 100% | 100% | 100% | 100% |
| JNE (mayor_id) | 98% | 98% | 98% | 98% | 99% | 99% | 99% | 99% |

## Mapeo elección → año/mandato

- 2015: elección 2014 (term_year 1)
- 2016: elección 2014 (term_year 2)
- 2017: elección 2014 (term_year 3)
- 2018: elección 2014 (term_year 4)
- 2019: elección 2018 (term_year 1)
- 2020: elección 2018 (term_year 2)
- 2021: elección 2018 (term_year 3)
- 2022: elección 2018 (term_year 4)

- 2015–2018 apunta a elección 2014: **True**
- 2019–2022 apunta a elección 2018: **True**

## Variables fiscales reales, razones y logs

- Reales: nominal / IPC * 100, IPC anual base 2021=100 (`config/ipc_peru_anual.csv`).
- `pim_to_pia_capital`: NaN si PIA real <= 0 o falta; `exec_rate_total`: NaN si PIM total real <= 0 o falta.
- Los tres logs son `ln(x)` para x > 0, no `log1p`; x <= 0 o ausente queda NaN.
- Porcentaje de ceros de la variable original sobre las 13.136 filas (no se convierten en log=0):

| variable_original | n_cero | pct_ceros | n_no_positivo_o_nan | n_log_valido |
|---|---:|---:|---:|---:|
| pia_capital_real | 5 | 0.038063 | 5 | 13131 |
| pim_capital_real | 0 | 0.000000 | 0 | 13136 |
| devengado_capital_real | 0 | 0.000000 | 0 | 13136 |

## Cobertura de deltas pre-elección

Los deltas son diferencias de extremos y exigen ambos valores observados; no hay imputación RENAMU.

| eleccion | delta | n_valido | pct_valido |
|---:|---|---:|---:|
| 2014 | delta_2012_2014_exec_rate_capital | 1838 | 98.079 |
| 2014 | delta_2012_2014_log_pim_capital_real | 1838 | 98.079 |
| 2014 | delta_2012_2014_log_devengado_capital_real | 1837 | 98.026 |
| 2014 | delta_2012_2014_pim_rdr_real | 1874 | 100.000 |
| 2018 | delta_2015_2018_exec_rate_capital | 1853 | 97.990 |
| 2018 | delta_2015_2018_log_pim_capital_real | 1853 | 97.990 |
| 2018 | delta_2015_2018_log_devengado_capital_real | 1853 | 97.990 |
| 2018 | delta_2015_2018_pim_rdr_real | 1872 | 98.995 |
| 2018 | delta_2014_2018_personal_planilla_homogeneo | 1842 | 97.409 |

## Atrición RENAMU 2022 y ganadores EPGP

- RENAMU 2022 (`anio_referencia`, encuesta 2023): **79** distritos sin `personal_planilla_homogeneo`; se conserva como no-respuesta genuina.
- `renamu_2022_attrition.csv`: porcentajes por departamento y Mann–Whitney bilateral con n y diferencia de medias; diagnóstico, no prueba de aleatoriedad.
- Atrición, margin_of_victory: n_missing=79, n_con_dato=1559, diferencia=-0.00100328006, p=0.921920728.
- Atrición, log_pim_capital_real: n_missing=79, n_con_dato=1563, diferencia=-1.03869981, p=5.52903371e-13.
- Atrición, exec_rate_capital: n_missing=79, n_con_dato=1563, diferencia=0.0368291081, p=0.0839452356.
- EPGP 2014: 361 distritos Gate 0; mayor_id=360 (99.723%); partido coincidente=359 (99.722% entre quienes tienen mayor_id).
- EPGP 2018: 361 distritos Gate 0; mayor_id=359 (99.446%); partido coincidente=355 (98.886% entre quienes tienen mayor_id).
- EPGP pooled: 722 distritos Gate 0; mayor_id=719 (99.584%); partido coincidente=714 (99.305% entre quienes tienen mayor_id).
- Gate 0 no tiene DNI: la coincidencia EPGP–JNE reportada es de partido del ganador, no identidad persona-a-persona. En 2018 hay 9 distritos reñidos ONPE fuera de Gate 0; la cobertura CV usa 361+361.

## Notas
- RENAMU se une por `anio_referencia` (encuesta del año publica al 31-dic del año anterior);
  el cruce con MEF y con el mandato usa el año calendario de la fila.
- Ningún merge multiplicó filas (validate='many_to_one' en los tres).
