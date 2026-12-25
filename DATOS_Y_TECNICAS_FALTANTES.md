# Contexto unificado para bajar datos e integrar técnicas nuevas

**Fecha de este relevamiento:** 2026-12-21. Complementa `README.md`, `dataset_description.md` y
`PIPELINE_RECONSTRUCTION.md`; no los reemplaza.

## 0. Regla de atribución

El repositorio es una **reconstrucción** del paper de experiencia municipal. El pipeline original
del manuscrito no existe en el expediente; la corrida archivada de `copia_integra_previa/` es del
otro paper de la agenda (`DEN_SEN`). Todo dato nuevo que se baje debe entrar a `data/raw/<fuente>/`
con su URL, fecha y hash, y convertirse a `data/processed/` por un script versionado. Nada de esto
autoriza a presentar los resultados como reproducción del manuscrito.

---

## 1. Qué se necesita bajar (y por qué falta)

| Prioridad | Dato faltante | Fuente oficial | Para qué técnica nueva | Estado de acceso 2026-12-21 |
|---|---|---|---|---|
| 1 | **PIA/PIM y devengado por municipalidad y año 2015–2022** | MEF, Consulta Amigable / SIAF | Denominador exógeno (PIA), PIM per cápita, intensidad de transferencias, dosis-respuesta, LATE | Parcial: `DETALLE_INVERSIONES.csv` (245 MB) solo trae `ANIO_PROCESO=2026`; series históricas por año requieren la API/SPARQL del SIAF o extracción manual de Consulta Amigable |
| 2 | **Series de ejecución previas a 2015** | MEF (misma fuente que el outcome) | Control negativo más fuerte y pre-tendencias | No descargado |
| 3 | **Capacidad administrativa (RENAMU)** | INEI | Control observado de capacidad, benchmarking de sensibilidad | Portal `datosabiertos.gob.pe` bloquea con 418; `gob.pe/institucion/inei` devolvió error interno |
| 4 | **Hojas de vida JNE y resultados electorales ONPE/INFOGOB** | JNE, ONPE | RD de elección estrecha, share re-elected, alineación política | Datos abiertos 418; INFOGOB es dinámico; 0 contiendas descargadas |
| 5 | **UBIGEO y roster previo al balanceo** | INEI / EL PERÚ | Clave territorial estable, describir los ~54 distritos excluidos | Sin crosswalk versionado |
| 6 | **IDH distrital y PBI distrital verificado** | PNUD, INEI | Reemplazar `IDH_DIST`/`PBI_DIST` con series citables | pxnd.pe con 403; el PDF INEI citado (Lib 1538) da 404 |
| 7 | **Presencia universidades/institutos** | SUNEDU, ESCALE/MINEDU | Escala provincial actual | No descargable ahora |
| 8 | **CUI/INFOBRAS por obra** | MEF, Contraloría | Desenlaces del mecanismo (estado, paralizaciones) | Solo factibilidad en prefijo; archivo completo pendiente |

**Lo que no se puede reconstruir de ninguna fuente** (según el expediente): la categoría exacta de
`DEN_SEN`, la fórmula de `EPGP` y la fecha de extracción del Excel recibido. Cualquier dato nuevo
resuelve lo faltante descriptivo, no la procedencia.

---

## 2. Hallazgos del Excel que condicionan las técnicas nuevas

Comprobado en la corrida de este relevamiento sobre `data/TESIS_PhD2 - DICOTOMICA.xlsx`:

- Panel balanceado 13.136 filas = 1.642 distritos × 8 años; sin duplicados distrito-año; muestra de
  casos completos 13.025 (excluye 111 por `A_EXFP`/`EDAD`).
- `EPGP` en [0.00001, 0.999999], masa en bordes (0.11 % ≤ 0.01; 1.5 % ≥ 0.99); media 0.680, SD
  0.222; media 2020 = 0.600 vs 0.697 en 2015. Justifica **fractional logit** y modelos con
  logit transformados.
- `A_EXFP` **varía dentro del distrito-término** (3.279 de 3.284 distrito-término con >1 valor
  distinto) y `EDAD` también (3.243). `A_EDUF`, `IDH_DIST`, `PBI_DIST`, `UNIV`, `INST` no varían
  dentro del distrito-término. Es decir, el diseño de “tratamiento fijo al inicio del mandato” del
  manuscrito no se sostiene tal cual con el libro: **chequear** si la recodificación actual es la que
  se documentó. (El expediente ya registraba A_EXFP +1 en 9.690/9.741 pares anuales.)
- 847 distritos cambian experiencia entre términos (manuscrito: 823), con 6 valores negativos
  recodificados a cero.
- `IDH_DIST` y `PBI_DIST` tienen variación anual dentro del distrito (8/8 años; 1 distrito con 7) →
  no pueden usarse como “predeterminados en 2015” sin fijar la fecha; y el 2015 debe describirse de
  dónde sale.
- `Logit_PBI_DIST` no es el control usado; el control es `log_PBI = ln(max(PBI_DIST, 1e-9))`.
- El libro tiene 65.680 celdas con fórmula; `EPGP` no tiene fórmulas → no se puede auditar el
  numerador/denominador desde el archivo.

---

## 3. Técnicas y su dependencia de datos

| Técnica | Ya reconstruida | Datos que falta | Código posible sin datos nuevos |
|---|---|---|---|
| OLS, FE distrito, TWFE, FE año, RE, primeras diferencias | Sí | — | — |
| DML LassoCV con folds por distrito (aprox.) | Sí | — | mejoras de nuisance, más folds |
| Fractional logit / glm binomial | No | — | **sí**, solo con el Excel |
| Cinelli–Hazlett exacto y Oster δ | Aprox. | R² exactos | **sí** con `sensemakr`-equivalente |
| Event study / DDD COVID con estimador de cohortes | No | — | **sí** con el Excel |
| Callaway–Sant’Anna / Sun–Abraham / Goodman-Bacon | No | — | **sí** con el Excel |
| Manski–Pepper bounds + bootstrap | No | definición operacional | parcial si se fija especificación |
| Causal forest / CATE / ranking de moderadores | No | — | **sí** con `sklearn`/`econml`-equivalente |
| Corrección de múltiples pruebas (BH, Romano–Wolf) | No | familia de pruebas | **sí** |
| IV / Hansen / Conley plausibly-exogenous | No | instrumentos | no |
| PIM per cápita e intensidad de transferencias | No | **datos MEF** (prioridad 1) | no |
| RD de elección estrecha | No | ONPE/JNE (prioridad 4) | no |
| Desenlaces de obra/INFOBRAS | No | MEF/Contraloría (prioridad 8) | no |
| Benchmarking observado de capacidad | No | RENAMU (prioridad 3) | no |

---

## 4. Plan de integración de datos nuevos

1. Crear `data/raw/<fuente>/` y guardar ahí el archivo original con su URL y fecha (no editar).
2. Crear `code/ingest_<fuente>.py` que lea `data/raw/` y escriba `data/processed/<fuente>.parquet`.
3. Definir una única llave territorial: `dist_id` (nombres) + tratar de obtener **UBIGEO**; mientras
   no haya crosswalk, validar por nombre normalizado y registrar conflictos.
4. Unir por `(dist_id, Años)` con validación de cardinalidad (una fila por distrito-año).
5. Registrar cada descarga en `FUENTES.md` (URL, fecha, tamaño, hash SHA-256, licencia).
6. No incorporar al análisis ninguna variable sin fecha de corte y definición documentada.

---

## 5. Estado del repositorio y bloqueos técnicos

- `code/reconstruct_results.py` ejecutado con `--output-dir` en scratch: OK, SHA verificado.
- `results/` está vacío en el snapshot git; `results/` y `code/__pycache__/` quedan sin trackear.
- `datosabiertos.gob.pe` responde **418** (WAF) desde este entorno; `gob.pe/institucion/inei` devolvió
  error interno; `sunedu.gob.pe`, `repositorio.inei.gob.pe` y `pe.undp.org` no respondieron o
  403/000. Solo el MEF (`fs.datosabiertos.mef.gob.pe`) y `inei.gob.pe` (índice temático) y
  `arxiv.org` respondieron.
- El servidor MEF sirvió `DETALLE_INVERSIONES.csv` completo (245.658.346 bytes, `Accept-Ranges`
  disponible), descargado a scratch el 2026-12-21. La API JSON `api.datosabiertos.mef.gob.pe` dio
  timeout de SSL; conviene probar `datosabiertos.mef.gob.pe` directo o el portal web.
- Sin credenciales ni scraping agresivo; cualquier descarga masiva de portal con WAF debe hacerse
  manualmente desde el navegador del usuario.

---

## 6. Rol de los subagentes

No hay subagentes activos en esta conversación ni instrucciones de delegación
(`spawn_subthread` no se ha usado y el entorno no trae perfiles de subagentes configurados). Todo
lo anterior fue ejecutado directamente. Si se quieren usar, las tareas naturales son: (a) ingesta de
cada fuente de la tabla §1, (b) implementación de cada técnica de §3, (c) revisión cruzada del
pipeline; para delegar explícitamente hay que pedirlo, porque el entorno no usa delegación por
omisión.
