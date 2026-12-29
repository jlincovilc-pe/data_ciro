# Reconstrucción del pipeline analítico

## Identidad y límites

No se encontró el pipeline original de `EoG_latex_source.pdf` ni un archivo de estimaciones de esa versión. El código de esta carpeta es una reconstrucción basada en el PDF, el Excel recibido y el cargador `io_panel.py` preservado en los insumos del expediente. No debe citarse como el código que generó históricamente el manuscrito.

La reconstrucción usa el PDF como versión objetivo. El DOCX es un manuscrito anonimizado relacionado; puede corresponder a una versión de envío distinta. El pipeline no sincroniza ni modifica los manuscritos.

## Flujo implementado

1. **Integridad y carga.** Comprueba el SHA-256 del Excel archivado; usa la hoja `DATA`; construye `dist_id` desde departamento, provincia y distrito; conserva `A_EXFP_original`, recodifica los seis negativos documentados a cero y deriva log-PBI, ruralidad, género e indicador de registro.
2. **Validación y muestras.** Comprueba el panel esperado (13.136 filas, 1.642 claves, ocho años y sin duplicados distrito-año). Exporta el panel derivado, una muestra de casos completos para el núcleo y otra para covariables ampliadas.
3. **Descriptivas.** Exporta faltantes, media, desviación, mediana y extremos de variables principales, más el flujo de muestra.
4. **Asociaciones.** Calcula OLS agrupado, FE de distrito, TWFE, TWFE sin GDP/HDI, FE de año, efectos aleatorios y primeras diferencias anuales estrictamente consecutivas. La especificación de nota de Tabla IV y la especificación ampliada disponible se separan porque el manuscrito enumera controles que no coinciden exactamente con la nota de esa tabla.
5. **DML.** Incluye un DML con LassoCV después de residualizar efectos fijos y con folds externos agrupados por distrito. Cinco folds y el ajuste interno son decisiones reconstruidas: el PDF no publica todos los parámetros ni los objetos entrenados. Por ello se marca como aproximación, no como reproducción exacta.
6. **Controles negativos.** Colapsa por municipio las dos gestiones; relaciona GDP/HDI de 2015 con experiencia/educación media entre municipios, con el cambio entre gestiones y con ese cambio entre los municipios que cambian experiencia. También estima el cambio de ejecución entre gestiones. La inferencia es asociativa.
7. **Sensibilidad y trazabilidad.** Calcula una aproximación del robustness value de Cinelli–Hazlett a partir del t de TWFE; genera un CSV de cobertura y una comparación contra cifras impresas en el PDF. Los valores publicados son puntos de comparación, no criterios de aprobación automática.

## Cifras del PDF que se usan como puntos de contraste

- Tabla IV: experiencia TWFE `0.00340`; educación TWFE `0.00182`; primeras diferencias experiencia `0.00805`; educación `0.00194`.
- Texto/abstract: ATE DML de experiencia `0.0033`, IC95% `[0.0015, 0.0051]`.
- Tabla V: asociación entre municipios de experiencia media con GDP 2015 `0.0787`; primera diferencia GDP `−0.0077`; municipios que cambian experiencia `0.0087`; primera diferencia de ejecución `0.0033`.
- Tabla VI: límite superior Manski–Pepper reconstruido en el PDF `0.0097`, IC bootstrap del límite `[0.0077, 0.0118]` e intervalo Imbens–Manski `[0, 0.0115]`.

Los tres últimos resultados de la lista no pueden certificarse solo comparando el código nuevo con esos valores. Para los valores DML y los errores estándar la asignación de folds y el código fuente de origen son relevantes.

## Resultados no reconstruidos

El pipeline deja expresamente sin reproducir, hasta recuperar código/especificaciones/datos adicionales:

- IV, Hansen y análisis Conley de plausibly-exogenous;
- límites Manski–Pepper y su bootstrap original, incluido el remuestreo de 2.000 municipios;
- Oster `δ` con la residualización y `R²` exactos del manuscrito;
- DDD de COVID, evento/trayectorias y correcciones Benjamini–Hochberg/Romano–Wolf de toda la familia de pruebas;
- causal forest, CATE y ranking de moderadores;
- sensibilidades basadas en PIM per cápita e intensidad de transferencias, variables/importes no presentes en el esquema del libro fuente;
- figuras, macros y construcción del manuscrito.

El PDF también menciona un bootstrap apareado de asociaciones estandarizadas y numerosos análisis auxiliares. No se generan intervalos nuevos para esos resultados sin especificación suficiente. `reconstruction_coverage.csv` registra estas diferencias al ejecutar el código.

## Uso seguro

Desde `data_ciro/`, `python3 code/reconstruct_results.py` escribe en `results/`. No ejecutar el antiguo `pipeline_proyecto2.py` del expediente para intentar generar estos resultados: su foco es otro manuscrito (`DEN_SEN`) y sus rutas pueden sobrescribir artefactos de su paquete histórico.
