# Descripción del dataset

## Archivo y procedencia

El archivo de datos incorporado es `data/TESIS_PhD2 - DICOTOMICA.xlsx`, hoja `DATA`, con la hoja auxiliar `LEYENDA`. Es una copia del insumo que se preserva en `copia_integra_previa/CIRO_INSUMOS_PARA_VERIFICACION/01_datos_originales/`.

- Tamaño registrado en el expediente: 5.826.145 bytes.
- SHA-256 registrado: `3dd7fd565e565a3a8fdf7991a971673eb8c5ce1b194f4cbb81f3719e158772c8b`.
- El manuscrito atribuye la ejecución presupuestaria al MEF; CV y atributos de alcaldes al JNE; variables de desarrollo a INEI/UNDP; y presencia de universidades e institutos a SUNEDU/MINEDU. Estas atribuciones aparecen en el manuscrito o en aclaraciones retrospectivas; no todas se corroboraron con descargas y fuentes primarias.

## Unidad, período y cobertura

El archivo documenta un panel balanceado de municipios distritales para 2015–2022:

- 13.136 filas (1.642 claves distritales × 8 años).
- Sin duplicados de clave-distrito y año en las validaciones archivadas.
- La clave reproducida por `code/io_panel.py` concatena `DEPARTAMENTOS|PROVINICIAS|DISTRITOS`. `PROVINICIAS` conserva la grafía de la columna fuente. La clave no es UBIGEO y no se recibió un crosswalk versionado que valide su estabilidad territorial.
- El expediente registra una muestra de casos completos de 13.025 filas. Las exclusiones se relacionan con 111 valores ausentes de `A_EXFP` y 108 de `EDAD` (conteos no exclusivos); no se debe interpretar cada recuento como filas distintas.

## Variables relevantes

| Campo analítico | Campo fuente / transformación | Uso y límite conocido |
|---|---|---|
| `EPGP` | Campo `EPGP` del Excel, sin transformación en el cargador | Resultado de ejecución. La leyenda habla de ejecución del gasto dirigido a proyectos de inversión; una declaración retrospectiva del productor habló de gasto total devengado/PIM. No se recibió fórmula, extracción ni conciliación que resuelva la discrepancia. |
| `A_EXFP` | Experiencia pública previa; negativos pasan a cero en `io_panel.py` | Tratamiento principal del manuscrito. Se preserva el campo de origen como `A_EXFP_original`; el expediente identifica seis valores negativos. La categoría y regla fuente no están verificadas de forma independiente. |
| `A_EDUF` | Años de educación formal | Segundo tratamiento del manuscrito. Definición atribuida a la leyenda/CV; no validada contra registros individuales. |
| `EDAD` | Edad del alcalde | Covariable. La identidad del alcalde y la continuidad anual de edad no se verificaron con identificadores JNE persona-mandato. |
| `DEN_SEN` | Campo de registro judicial/electoral recibido | Covariable ética en el manuscrito de `data_ciro`; la categoría puede mezclar denuncias y sentencias según la aclaración retrospectiva. Cero significa valor codificado, no ausencia acreditada. |
| `IDH_DIST` | Índice de desarrollo humano distrital recibido | Covariable/control negativo. No se recibieron edición, fórmula ni series fuente que confirmen años/unidades. |
| `PBI_DIST`, `log_PBI` | `log_PBI = ln(max(PBI_DIST, 1e-9))` en `io_panel.py` | Control/resultados negativos. Unidad monetaria, fuente temporal y regla de interpolación no están corroboradas. |
| `GEN`, `mujer` | `mujer = 1` si `GEN == 1` | Género según codificación de la leyenda; fuente no corroborada. |
| `ZON`, `rural` | `rural = 1` si `ZON == 1` | Clasificación rural/urbana según la leyenda; fuente no corroborada. |
| `REG`, `PROF`, `UNIV`, `INST` | Región, profesión y conteos de universidades/institutos | Variables del libro disponibles para especificaciones auxiliares. No se verificaron edición, escala territorial ni fechas. |

El esquema del Excel **no incluye** importes PIA/PIM en soles ni categorías de intensidad de transferencias. El manuscrito menciona controles presupuestarios de ese tipo, pero no pueden reconstruirse desde este libro. Tampoco se incluye una nómina de municipios no observados antes del balanceo.

## Archivos derivados

Al ejecutar `code/reconstruct_results.py`, se generan en `results/`:

- `analysis_panel.csv`: panel transformado por el cargador, conservando las variables fuente y derivadas.
- `analysis_sample_core.csv`: casos completos requeridos por el bloque principal del pipeline.
- `sample_flow.csv` y `descriptive_statistics.csv`.
- Estimaciones de panel, controles negativos, sensibilidad disponible, comparación con cifras del PDF y cobertura de reproducibilidad.

El CSV `analysis_panel.csv` que existía en la corrida histórica de `DEN_SEN` no se presenta aquí como el dataset original del paper de experiencia: era una derivación para otra pregunta y omitía campos del libro fuente.

## Advertencia de inferencia

La copia y las comprobaciones estructurales permiten describir el archivo recibido; no validan los constructos, la representatividad ni el diseño causal. Los resultados reconstruidos deben citarse como análisis del panel recibido y con las reservas del expediente.
