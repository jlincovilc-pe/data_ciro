# RENAMU personal — fecha de referencia, salto 2019→2020 y continuidad 2015–2022

Cuadro: `reports/renamu_series_continuity.csv`. La tabla `data/interim/renamu_capacity.parquet`
ahora trae `anio_encuesta` (= año del ZIP) y `anio_referencia` (año calendario real del dato).
**El cruce con MEF y con el mandato del alcalde debe hacerse por `anio_referencia`** (Gate 4).

## Definiciones literales del PDF del diccionario RENAMU (columna total)

| ZIP | columna total | definición literal en el PDF | anio_referencia |
|---|---|---|---|
| 2015 | `P21_T` | "Personal de la municipalidad, al 31 de diciembre del 2014" (dicc. 2015) | 2014 |
| 2016 | `P21_T` | "al 31 de diciembre 2015" | 2015 |
| 2017 | `P21D_T` | "al 31 de diciembre 2016" | 2016 |
| 2018 | `P20D_T` | "Total personal / 31 de diciembre 2017" | 2017 |
| 2019 | `P20D_T` | "Total personal / 31 de diciembre 2018" | 2018 |
| 2020 | `P19D_T` | "Total personal / 31 de diciembre 2019" | 2019 |
| 2021 | `P19D_T` | "Total personal / 31 de diciembre 2020" | 2020 |
| 2022 | `P19D_T` | "Total personal / 31 de diciembre 2021" | 2021 |

Todas las encuestas 2015–2022 preguntan "al 31 de diciembre del año anterior" (rezago de 1 año).
Cada año calendario 2014–2021 tiene exactamente una encuesta → la llave `(UBIGEO, anio_referencia)` es única.

## Causa exacta del salto −55 % entre 2019 y 2020

No es un cambio de respuesta: **cambia el universo capturado**. En la tabla de personal
(2015–2019) el total incluye el bloque **"Servicio de terceros (Locación de Servicios)"**
(columnas `P21_SM/SH` / `P20D_SM/SH`, mujer/hombre). En 2020–2022 ese bloque **se elimina**
de la tabla: solo quedan 276 nombrado+contratado, DL 728 (L), CAS (V) y personal de vigilancia
(LM/LH/VM/VH) —no hay `P19D_SM/SH`—. La mediana cae de 33 a 15 porque la locación de servicios
(media ≈ 32 personas por municipalidad en 2019: `P20D_SM` 12.0 + `P20D_SH` 20.3) deja de contarse.

Verificación numérica en los datos:
- 2019: media `P20D_T` = 118.4; `P20D_SM` = 12.0, `P20D_SH` = 20.3 (suma 32.3 de locación).
- 2020: media `P19D_T` = 90.6 (118.4 − 32.3 ≈ 86; el resto es variación de encuestados).
- `P19_1_T..P19_7_T` (funcionarios, profesionales, técnicos, auxiliares, obreros limpieza,
  obreros otros, vigilancia) suman exactamente `P19D_T` en 2020 (suma de componentes = total).
- No existe otra columna "total" alternativa en 2020–2022: solo `P19D_T` y el desglose por
  categoría/regimen (DL276 / DL728 / CAS, MUJER/HOMBRE, 31 dic).

En 2017→2018 solo cambia el código de pregunta (`P21D_T` → `P20D_T`); mediana 33→32.
En 2018→2019 el total es `P20D_T` (al 31-dic-2018) —no se solapa con `anio_referencia` 2018
del ZIP 2019, ojo al cruzar: el `anio_referencia` de 2018 y 2019 encuesta es 2017 y 2018
respectivamente, así que cada año calendario 2015–2021 tiene exactamente una encuesta.

## `personal_tecnico`

Solo existe desde 2020 (`P19_3_T` "Total personal / Empleados / Técnicos"). En 2015–2019 la
pregunta no existía → queda **NaN** (no 0), `pct_missing = 1.0`.

## Implicación para el panel

Usar `personal_directivos`, `personal_profesional` (continuas 2015–2022) o el log de
`personal_total` con dummy de vintage (2015–2019 vs 2020–2022) o de año, porque la mediana de
`personal_total` cambia de definición en 2020.


## Serie homogénea (agregado 2026-12)

Dos columnas nuevas en `renamu_capacity.parquet` (verificadas contra los diccionarios PDF):

- `personal_locacion_servicios`: suma `P21_SM+P21_SH` (encuestas 2015–2016), `P21D_SM+P21D_SH` (2017),
  `P20D_SM+P20D_SH` (2018–2019); **NaN** en 2020+ (la pregunta desaparece).
- `personal_planilla_homogeneo`: `personal_total − personal_locacion_servicios` en 2015–2019;
  `personal_total` en 2020+.

`anio_referencia` de la encuesta 2015 es 2014 (ver tabla de arriba): por eso la serie en
el panel cubre `anio` 2015–2018 con `personal_locacion_servicios`, encuestas 2015–2019
(rango de encuestas 2015–2019 → años panel 2015–2018), y queda 100 % `NaN` en
2019–2022.

Mediana de `personal_planilla_homogeneo` por año de referencia (2014–2022):

| ref | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 |
|---|---|---|---|---|---|---|---|---|---|
| mediana | 14 | 14 | 14 | 13 | 14 | 15 | 16 | 16 | 17 |
| media | 79.0 | 85.5 | 86.8 | 83.5 | 86.1 | 90.6 | 95.4 | 94.5 | 100.0 |

**Desaparece el salto artificial** (antes 33→15 en 2019→2020): con la planilla homogénea la mediana
crece de forma continua 14→17. No hay otra categoría que entre o salga del bloque de personal además
de Locación de Servicios (verificado: mismos bloques 276/728/CAS/vigilancia en 2015–2019 y 2020+).

RENAMU 2023 (encuesta, ref. 2022) descargada: cubre `anio_referencia == 2022` (1.891 distritos,
missing 4.2% de la variable). Master panel: cobertura RENAMU 2022 pasó de 0% a 95%.
