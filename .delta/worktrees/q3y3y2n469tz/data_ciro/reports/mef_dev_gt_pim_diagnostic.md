# Diagnóstico `devengado > pim` en MEF

## Resumen

- El 9–14 % de `reports/mef_anomalies.csv` es a nivel de **filas crudas** del CSV `comparativo_gastos` (cada fila = una combinación de pliego/ejecutora/proyecto/meta/fuente/rubro/categoría/etc.).
- A nivel de **celda agregada `(ubigeo_inei, anio)`** en `mef_fiscal_panel.parquet`: **0 %** tanto para total como para capital en todos los años (2012–2026). El máximo de `devengado_total_nom/pim_total_nom` es ≤ 1.0 (redondeo).
- Por qué hay filas crudas con `devengado > pim`: son filas con **`PIM = 0` y `devengado > 0`** (p. ej. `TIPO_TRANSACCION = 2`, registros de regularización/anulación o traslados contables: mismo caso PIA 0, CERTIFICADO 0, COMPROMETIDO = DEVENGADO = GIRADO > 0). Al agregar por ubigeo+año el PIM positivo de otras filas compensa y el cociente queda ≤ 1.
- Los tres ZIP (`2012_2016`, `2017_2021`, `2022_2026`) no se solapan en años: cada año calendario aparece en un solo CSV. 2025 y 2026 tienen cifras idénticas (avance informativo del último bloque). No hay duplicación de filas por año.
- **Columnas mensuales**: `comparativo_gastos` trae solo **acumulados anuales** por año (PIA_YYYY, PIM_YYYY, CERTIFICADO_YYYY, COMPROMETIDO_ANUAL_YYYY, COMPROMETIDO_YYYY, DEVENGADO_YYYY, GIRADO_YYYY); no hay columnas mensuales (ENERO…DICIEMBRE), por lo que no se calculó `devengado_dic_nom` / `share_devengado_dic`.
- **RO y RDR (Fase 4B)**: `pim_ro_nom/devengado_ro_nom` usan estrictamente `FUENTE_FINANCIAMIENTO == '00' AND RUBRO == '1'`; `pim_rdr_nom/devengado_rdr_nom` usan `FUENTE_FINANCIAMIENTO == '09' AND RUBRO == '2'` (RECURSOS DIRECTAMENTE RECAUDADOS). Esta definición sustituye el anterior RO por fuente **o** rubro, que mezclaba conceptos. En `mef_fiscal_panel` (28275 filas, 23 columnas, 2012–2026): cero negativos en ambas subseries, `devengado <= pim` en las 28275/28275 celdas y `PIM > 0` en 28032 (RO) y 27914 (RDR). `reports/mef_anomalies.csv` y los porcentajes de esta tabla se refieren a totales, no a las subseries RO/RDR.

## (a) Celdas `(ubigeo_inei, anio)` con devengado > pim (en %)

|   anio |    n |   pct_dev_gt_pim_total |   pct_dev_gt_pim_capital |   p50_r |   p90_r |   p95_r |   p99_r |   max_r |   p50_c |   p90_c |   p95_c |   p99_c |   max_c |
|-------:|-----:|-----------------------:|-------------------------:|--------:|--------:|--------:|--------:|--------:|--------:|--------:|--------:|--------:|--------:|
|   2012 | 1874 |                      0 |                        0 |   0.757 |   0.912 |   0.938 |   0.972 |   0.992 |   0.728 |   0.928 |   0.957 |   0.989 |   1     |
|   2013 | 1874 |                      0 |                        0 |   0.746 |   0.881 |   0.908 |   0.951 |   0.991 |   0.7   |   0.888 |   0.924 |   0.969 |   1     |
|   2014 | 1874 |                      0 |                        0 |   0.826 |   0.948 |   0.964 |   0.985 |   0.996 |   0.822 |   0.963 |   0.979 |   0.995 |   1     |
|   2015 | 1874 |                      0 |                        0 |   0.782 |   0.933 |   0.953 |   0.98  |   0.998 |   0.742 |   0.946 |   0.97  |   0.991 |   1     |
|   2016 | 1874 |                      0 |                        0 |   0.779 |   0.914 |   0.94  |   0.972 |   0.996 |   0.735 |   0.923 |   0.953 |   0.985 |   1     |
|   2017 | 1889 |                      0 |                        0 |   0.77  |   0.913 |   0.939 |   0.966 |   0.989 |   0.71  |   0.92  |   0.953 |   0.983 |   0.999 |
|   2018 | 1889 |                      0 |                        0 |   0.784 |   0.943 |   0.965 |   0.986 |   0.996 |   0.736 |   0.953 |   0.976 |   0.995 |   1     |
|   2019 | 1889 |                      0 |                        0 |   0.757 |   0.911 |   0.937 |   0.977 |   0.996 |   0.698 |   0.908 |   0.941 |   0.984 |   0.998 |
|   2020 | 1889 |                      0 |                        0 |   0.694 |   0.879 |   0.911 |   0.957 |   0.995 |   0.601 |   0.877 |   0.929 |   0.982 |   1     |
|   2021 | 1889 |                      0 |                        0 |   0.778 |   0.919 |   0.943 |   0.974 |   0.996 |   0.709 |   0.919 |   0.957 |   0.988 |   1     |
|   2022 | 1892 |                      0 |                        0 |   0.801 |   0.947 |   0.963 |   0.986 |   0.999 |   0.729 |   0.949 |   0.973 |   0.994 |   1     |
|   2023 | 1892 |                      0 |                        0 |   0.8   |   0.942 |   0.963 |   0.984 |   0.996 |   0.709 |   0.951 |   0.975 |   0.998 |   1     |
|   2024 | 1892 |                      0 |                        0 |   0.746 |   0.91  |   0.936 |   0.974 |   1     |   0.639 |   0.906 |   0.949 |   0.985 |   1     |
|   2025 | 1892 |                      0 |                        0 |   0.83  |   0.949 |   0.964 |   0.984 |   1     |   0.782 |   0.956 |   0.976 |   0.995 |   1     |
|   2026 | 1892 |                      0 |                        0 |   0.83  |   0.949 |   0.964 |   0.984 |   1     |   0.782 |   0.956 |   0.976 |   0.995 |   1     |

## (b) Percentiles de ratios

La tabla anterior ya incluye p50/p90/p95/p99/max de `devengado_total_nom/pim_total_nom` (columnas `_r`) y de `exec_rate_capital` (columnas `_c`).

## (c) Top 10 casos extremos 2020 (ratio mayor)

|   ubigeo_inei |    pia_total_nom |   pim_total_nom |   certificado_total_nom |   comprometido_total_nom |   devengado_total_nom |   girado_total_nom |     r |
|--------------:|-----------------:|----------------:|------------------------:|-------------------------:|----------------------:|-------------------:|------:|
|        030211 | 928488           |     1.5733e+06  |             1.57298e+06 |              1.56556e+06 |           1.56556e+06 |        1.56556e+06 | 0.995 |
|        061308 |      3.21126e+06 |     5.33129e+06 |             5.26532e+06 |              5.2359e+06  |           5.23387e+06 |        5.23387e+06 | 0.982 |
|        081307 |      1.97346e+06 |     2.34904e+06 |             2.32233e+06 |              2.30961e+06 |           2.30309e+06 |        2.30108e+06 | 0.98  |
|        081104 |      1.11305e+07 |     1.21934e+07 |             1.19457e+07 |              1.19415e+07 |           1.19298e+07 |        1.19093e+07 | 0.978 |
|        151026 | 519292           |     2.10538e+06 |             2.07593e+06 |              2.05945e+06 |           2.05945e+06 |        2.05945e+06 | 0.978 |
|        081302 |      8.0117e+06  |     1.06482e+07 |             1.05298e+07 |              1.04751e+07 |           1.03486e+07 |        1.03456e+07 | 0.972 |
|        210113 |      1.71066e+06 |     2.71014e+06 |             2.63232e+06 |              2.63232e+06 |           2.63232e+06 |        2.63232e+06 | 0.971 |
|        080503 |      6.25084e+06 |     6.7626e+06  |             6.58035e+06 |              6.56104e+06 |           6.56104e+06 |        6.56074e+06 | 0.97  |
|        220703 | 581649           |     5.41858e+06 |             5.29708e+06 |              5.24243e+06 |           5.24243e+06 |        5.24243e+06 | 0.967 |
|        080103 |      3.88856e+06 |     8.0563e+06  |             7.77848e+06 |              7.77587e+06 |           7.77143e+06 |        7.76854e+06 | 0.965 |

## Cómo se contabilizó la anomalía

- `mef_anomalies.csv` cuenta filas crudas M con `dev > pim + 1e-6` y filas negativas. `pct_dev_gt_pim` = filas con dev>pim / filas M del año.
- Diagnóstico a nivel de celda: `0 %` en todos los años (`pct_dev_gt_pim_total`, `pct_dev_gt_pim_capital`).
- Los casos extremos son legítimos: en las diez celdas del top 10 se cumple `pim>0`, `pia<pim`, `devengado<=pim` y `girado<=comprometido<=certificado<=pim`; la identidad de la cascada de ejecución no es universal en el panel (a nivel total, `girado>comprometido` en 0.011 % de las filas y `comprometido>certificado` en 0.106 %, pero `certificado>pim` en 0 %), y por eso se verificó en las celdas extremas.
