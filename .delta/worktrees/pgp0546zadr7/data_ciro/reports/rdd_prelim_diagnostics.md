# Diagnósticos preliminares del RDD (sin CVs JNE)

## Elección 2014 — distribución de `margin_of_victory`

- n = 1634 (sin mismatches: 1631); mediana = 0.121; p25 = 0.056; p75 = 0.214; share margin==0: 0.003
- Test de densidad (rddensity, p=2) con todos: T = nan, p = nan
- Test de densidad sin mismatches: T = nan, p = nan
- NOTA densidad: running variable no firmado (todo >= 0): falta running_var (CVs JNE)
- Forma del margen (conteos por bin): [0.000,0.005)=42, [0.005,0.010)=32, [0.010,0.020)=86, [0.020,0.050)=201, [0.050,0.100)=331, [0.100,0.200)=486, [0.200,0.500)=435, [0.500,1.010)=21

## Balance local (ventana margin ≤ 0.05; near = margin ≤ 0.01), elección 2014

| covariate                       |    mean_near |     mean_far |             diff |               se |      t |     p |   n |
|:--------------------------------|-------------:|-------------:|-----------------:|-----------------:|-------:|------:|----:|
| pre_certificado_total_nom       |  9.72363e+06 |  7.75865e+06 |      3.62564e+06 |      2.56874e+06 |  1.411 | 0.159 | 361 |
| pre_comprometido_total_nom      |  9.02567e+06 |  7.42409e+06 |      3.15094e+06 |      2.47114e+06 |  1.275 | 0.203 | 361 |
| pre_devengado_canon_nom         |  3.43175e+06 |  2.86946e+06 |      1.26847e+06 | 916448           |  1.384 | 0.167 | 361 |
| pre_devengado_capital_nom       |  5.58555e+06 |  4.45227e+06 |      1.98998e+06 |      1.0058e+06  |  1.979 | 0.049 | 361 |
| pre_devengado_corriente_nom     |  3.27967e+06 |  2.81549e+06 |      1.08935e+06 |      1.888e+06   |  0.577 | 0.564 | 361 |
| pre_devengado_foncomun_nom      |  2.02777e+06 |  1.28825e+06 | 868352           | 369847           |  2.348 | 0.019 | 361 |
| pre_devengado_ro_nom            |  1.95637e+06 |  1.22151e+06 | 888932           | 430382           |  2.065 | 0.04  | 361 |
| pre_devengado_total_nom         |  8.94649e+06 |  7.36789e+06 |      3.09501e+06 |      2.45947e+06 |  1.258 | 0.209 | 361 |
| pre_exec_rate_capital           |  0.706       |  0.724       |     -0.029       |      0.023       | -1.262 | 0.208 | 361 |
| pre_girado_total_nom            |  8.9282e+06  |  7.33966e+06 |      3.09234e+06 |      2.4519e+06  |  1.261 | 0.208 | 361 |
| pre_pia_capital_nom             |  2.85693e+06 |  2.40077e+06 | 894756           | 715810           |  1.25  | 0.212 | 361 |
| pre_pia_corriente_nom           |  3.16899e+06 |  2.60434e+06 |      1.27156e+06 |      1.70891e+06 |  0.744 | 0.457 | 361 |
| pre_pia_total_nom               |  6.06657e+06 |  5.04925e+06 |      2.18723e+06 |      2.12487e+06 |  1.029 | 0.304 | 361 |
| pre_pim_canon_nom               |  5.06471e+06 |  4.11849e+06 |      2.22615e+06 |      1.3274e+06  |  1.677 | 0.094 | 361 |
| pre_pim_capital_nom             |  8.18134e+06 |  6.49635e+06 |      3.19048e+06 |      1.49932e+06 |  2.128 | 0.034 | 361 |
| pre_pim_corriente_nom           |  3.89826e+06 |  3.31221e+06 |      1.34664e+06 |      2.15445e+06 |  0.625 | 0.532 | 361 |
| pre_pim_foncomun_nom            |  2.38729e+06 |  1.48233e+06 |      1.08719e+06 | 433470           |  2.508 | 0.013 | 361 |
| pre_pim_ro_nom                  |  2.63469e+06 |  1.74419e+06 |      1.13639e+06 | 588678           |  1.93  | 0.054 | 361 |
| pre_pim_total_nom               |  1.21747e+07 |  9.92239e+06 |      4.56634e+06 |      3.08216e+06 |  1.482 | 0.139 | 361 |
| pre_personal_total              | 79.919       | 60.509       |     30.272       |     30.068       |  1.007 | 0.315 | 361 |
| pre_personal_directivos         | 10.135       | 10.683       |      1.817       |      3.197       |  0.568 | 0.57  | 361 |
| pre_personal_profesional        | 16.541       |  8.878       |      6.867       |      6.123       |  1.122 | 0.263 | 361 |
| pre_personal_locacion_servicios | 27.676       | 20.948       |     10.675       |      8.564       |  1.247 | 0.213 | 361 |
| pre_personal_planilla_homogeneo | 52.243       | 39.561       |     19.597       |     26.101       |  0.751 | 0.453 | 361 |
| same_party_as_2010              |  0.081       |  0.087       |      0.007       |      0.05        |  0.137 | 0.891 | 361 |

## Elección 2018 — distribución de `margin_of_victory`

- n = 1674 (sin mismatches: 1670); mediana = 0.119; p25 = 0.055; p75 = 0.208; share margin==0: 0.004
- Test de densidad (rddensity, p=2) con todos: T = nan, p = nan
- Test de densidad sin mismatches: T = nan, p = nan
- NOTA densidad: running variable no firmado (todo >= 0): falta running_var (CVs JNE)
- Forma del margen (conteos por bin): [0.000,0.005)=40, [0.005,0.010)=46, [0.010,0.020)=62, [0.020,0.050)=222, [0.050,0.100)=345, [0.100,0.200)=511, [0.200,0.500)=430, [0.500,1.010)=18

## Balance local (ventana margin ≤ 0.05; near = margin ≤ 0.01), elección 2018

| covariate                       |    mean_near |     mean_far |              diff |               se |      t |     p |   n |
|:--------------------------------|-------------:|-------------:|------------------:|-----------------:|-------:|------:|----:|
| pre_certificado_total_nom       |  9.79756e+06 |  1.15574e+07 |      -7.00782e+06 |      3.74867e+06 | -1.869 | 0.062 | 370 |
| pre_comprometido_total_nom      |  7.77496e+06 |  9.62787e+06 |      -6.44967e+06 |      3.21255e+06 | -2.008 | 0.045 | 370 |
| pre_devengado_canon_nom         |  3.26884e+06 |  2.13629e+06 |  710720           | 907401           |  0.783 | 0.434 | 370 |
| pre_devengado_capital_nom       |  5.00023e+06 |  5.37891e+06 |      -1.98308e+06 |      1.23289e+06 | -1.608 | 0.109 | 370 |
| pre_devengado_corriente_nom     |  2.5999e+06  |  4.0334e+06  |      -4.27139e+06 |      2.10846e+06 | -2.026 | 0.044 | 370 |
| pre_devengado_foncomun_nom      |  1.45667e+06 |  2.26863e+06 |      -2.02918e+06 | 904135           | -2.244 | 0.025 | 370 |
| pre_devengado_ro_nom            |  1.32629e+06 |  1.73815e+06 | -556248           | 494962           | -1.124 | 0.262 | 370 |
| pre_devengado_total_nom         |  7.61913e+06 |  9.49284e+06 |      -6.33837e+06 |      3.13969e+06 | -2.019 | 0.044 | 370 |
| pre_exec_rate_capital           |  0.665       |  0.689       |      -0.005       |      0.022       | -0.228 | 0.819 | 370 |
| pre_girado_total_nom            |  7.58929e+06 |  9.46292e+06 |      -6.3219e+06  |      3.13135e+06 | -2.019 | 0.044 | 370 |
| pre_pia_capital_nom             |  2.23073e+06 |  1.78783e+06 | -571814           | 901324           | -0.634 | 0.526 | 370 |
| pre_pia_corriente_nom           |  2.09524e+06 |  3.51178e+06 |      -3.97497e+06 |      1.89016e+06 | -2.103 | 0.036 | 370 |
| pre_pia_total_nom               |  4.3572e+06  |  5.34037e+06 |      -4.55078e+06 |      2.58911e+06 | -1.758 | 0.08  | 370 |
| pre_pim_canon_nom               |  5.86474e+06 |  3.16677e+06 |       2.20329e+06 |      1.7919e+06  |  1.23  | 0.22  | 370 |
| pre_pim_capital_nom             |  8.75181e+06 |  8.29257e+06 |      -2.05827e+06 |      2.19884e+06 | -0.936 | 0.35  | 370 |
| pre_pim_corriente_nom           |  3.2299e+06  |  4.67879e+06 |      -4.59891e+06 |      2.41051e+06 | -1.908 | 0.057 | 370 |
| pre_pim_foncomun_nom            |  1.71499e+06 |  2.64145e+06 |      -2.4021e+06  |      1.0572e+06  | -2.272 | 0.024 | 370 |
| pre_pim_ro_nom                  |  1.98394e+06 |  2.5385e+06  | -820616           | 755786           | -1.086 | 0.278 | 370 |
| pre_pim_total_nom               |  1.20077e+07 |  1.30577e+07 |      -6.73446e+06 |      4.27568e+06 | -1.575 | 0.116 | 370 |
| pre_personal_total              | 56.43        | 84.838       |     -72.562       |     37.071       | -1.957 | 0.051 | 370 |
| pre_personal_directivos         |  4.535       |  5.359       |      -0.617       |      1.582       | -0.39  | 0.697 | 370 |
| pre_personal_profesional        | 11.674       | 11.525       |       0.308       |      3.554       |  0.087 | 0.931 | 370 |
| pre_personal_locacion_servicios | 20.791       | 23.972       |      -3.417       |      6.978       | -0.49  | 0.625 | 370 |
| pre_personal_planilla_homogeneo | 35.64        | 60.866       |     -69.145       |     35.43        | -1.952 | 0.052 | 370 |
| same_party_as_2010              |  0.07        |  0.081       |       0           |      0.049       |  0.008 | 0.993 | 370 |

## Nota
- `margin_of_victory` es no negativo (1.º vs 2.º); el running variable firmado
  (`running_var` = ±margen del candidato más experimentado) requiere los CVs del JNE,
  aún NaN. El test de densidad se aplica a la distribución observada del margen y se
  repite excluyendo los `mismatch` ONPE-JNE como chequeo de sensibilidad.
