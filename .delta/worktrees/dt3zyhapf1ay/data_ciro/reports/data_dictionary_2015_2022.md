# Diccionario de datos — panel municipal Perú 2015–2022

Diccionario único de las cuatro tablas que componen la base del repositorio. Todas las
cifras de filas, columnas, nulos y rangos se leyeron de los parquet reales; los bloques
semánticos vienen de `reports/master_panel_audit.md`, `PLAN.md`, `config/rdd_prespec.md`,
`reports/fase4b_audit.md`, `reports/rdd_collection_readiness.md` y de los docstrings de
`src/fiscal_variables.py`, `src/02_mef_budget.py`, `src/03_electoral_rdd.py`,
`src/04_renamu_capacity.py` y `src/05b_rdd_pre_covariates.py`.

Regla de lectura obligatoria: `ubigeo_inei`, `ubigeo_onpe` y `mayor_id` son **texto de 6
dígitos con ceros a la izquierda** (p. ej. `060803`). Siempre `dtype=str`; nunca
convertirlos a número (ver `reports/calibration_30_coding_guide.md` §1).

---

## 1. Las cuatro tablas

| # | archivo | filas | columnas | clave primaria | duplicados |
|---|---|---:|---:|---|---:|
| 1 | `data/processed/master_panel.parquet` | 13.136 | 118 | `(ubigeo_inei, anio)` | 0 |
| 2 | `data/interim/mef_fiscal_panel.parquet` | 28.275 | 23 | `(ubigeo_inei, anio)` | 0 |
| 3 | `data/interim/rdd_pre_treatment_covariates.parquet` | 3.765 | 59 | `(ubigeo_inei, eleccion)` | 0 |
| 4 | `data/interim/onpe_district_margins.parquet` | 4.940 | 29 | `(ubigeo_onpe, anio_eleccion)` | 0 |

Notas de clave y cobertura verificadas:

- Tabla 1: 1.642 distritos × 8 años (2015–2022), 1.642 filas por año. `eleccion` toma
  {2014, 2018} (6.568 cada uno) y `term_year` {1,2,3,4} (3.284 cada uno):
  2015–2018 → elección 2014; 2019–2022 → elección 2018.
- Tabla 2: años 2012–2026 (15 años), más amplia que el panel; 1.894 ubigeos únicos.
  Filas por año: 1.874 (2012–2016), 1.889 (2017–2021), 1.892 (2022–2026).
- Tabla 3: 1.874 filas para `eleccion == 2014` + 1.891 para `eleccion == 2018`;
  1.891 ubigeos únicos.
- Tabla 4: 0 duplicados también por `(ubigeo_inei, anio_eleccion)`; años 2010: 1.619,
  2014: 1.646, 2018: 1.675.

SHA-256 del panel maestro tal como se lee hoy:
`f804ef813325317a8e9ab67fc5d08526183e7f7bf98e9fd1a7aedb66676cd888`
(13.136 × 118, 5.780.814 bytes). El CSV `data/processed/master_panel.csv` se regenera
con las mismas 118 columnas y el mismo contenido (`ubigeo_inei` como texto de 6
dígitos) cuando el exportador de CSV corre sobre este parquet.

---

## 2. `data/processed/master_panel.parquet` — 13.136 × 118

Panel municipal anual (Gate 4). Una fila por distrito y año calendario. Ensambla
ONPE (margen del mandato), RENAMU (capacidad administrativa), MEF (presupuesto y
ejecución) y EPGP (características del alcalde en el primer año del mandato).

Además de las 98 columnas originales, el panel trae **20 columnas de calidad**
(documentadas en §2.7, §2.8 y §2.9, generadas por `src/qa_master_panel.py`): 9 atributos del
alcalde en el primer año del mandato (`*_t1`), 8 banderas booleanas de anomalía y 3
alias de comodidad. Ninguna de ellas modifica las columnas originales; las banderas
señalan observaciones para revisión y las anomalías de la fuente se conservan sin
corregir (§6.9).

### 2.1 Identificación territorial y temporal

| columna | tipo | significado |
|---|---|---|
| `DEPARTAMENTOS` | texto | Departamento del distrito (nombre INEI). |
| `PROVINICIAS` | texto | Provincia del distrito. |
| `DISTRITOS` | texto | Nombre del distrito (con `_` en nombres compuestos; ver `distrito_label` en §2.9). |
| `depto_norm` | texto | Departamento normalizado (minúsculas/sin tildes) usado para cruzar ONPE–JNE–EPGP. |
| `prov_norm` | texto | Provincia normalizada. |
| `dist_norm` | texto | Distrito normalizado. |
| `dist_id` | texto | Identificador de distrito normalizado (`depto_norm_prov_norm_dist_norm`). |
| `ubigeo_inei` | texto 6 dígitos | Código INEI del distrito (ceros a la izquierda; leer como `str`). |
| `anio` | entero | Año calendario de la observación, 2015–2022. |
| `eleccion` | entero | Elección que eligió al alcalde del mandato (2014 o 2018). |
| `term_year` | entero | Año del mandato (1–4): 2015–2018 → 1–4 con elección 2014; 2019–2022 → 1–4 con elección 2018. |

### 2.2 Bloque electoral ONPE / JNE (margen del mandato)

| columna | tipo | significado |
|---|---|---|
| `margin_of_victory` | real [0,1] | `(votos_1ro − votos_2do) / (votos_1ro + votos_2do)` de la elección del mandato (ONPE). |
| `votos_1ro` | entero | Votos del partido más votado en el distrito. |
| `votos_2do` | entero | Votos del segundo partido más votado. |
| `partido_1ro` | texto | Agrupación política más votada (ganadora ONPE). |
| `partido_2do` | texto | Agrupación política en segundo lugar. |
| `mayor_id` | texto 6 dígitos (DNI) | Documento de identidad del alcalde electo según JNE (Autoridades Electas); texto, no número. |
| `mayor_partido` | texto | Partido del alcalde electo según JNE, para contrastar con ONPE. |
| `onpe_jne_match` | booleano | `True` si `partido_1ro` normalizado == `mayor_partido` normalizado. |
| `onpe_jne_status` | texto | `match` (12.948), `jne_missing` (148), `mismatch` (28), `no_jne_year` (0 en el panel), 12 nulos (3 mandatos de 2018 sin ONPE). |

`onpe_jne_status = mismatch` significa que el partido ganador ONPE no coincide con el
partido del alcalde electo JNE (puede ser alianza/coalición o elección complementaria;
revisar manualmente). `jne_missing` = no hay `mayor_partido` en JNE. El estatus se repite
en los 4 años del mandato, so 28 filas `mismatch` en el panel = 7 mandatos × 4 años y
148 filas `jne_missing` = 37 mandatos × 4 años. La conciliación completa
4.940 (ONPE) vs 3.284 (panel) está en §6.3.

### 2.3 Bloque EPGP (alcalde en el primer año del mandato)

Características del alcalde distrital que ingresa en la gestión (fila con `term_year`
del mandato). **Definición interna no documentada** se aplica a las columnas de EPGP
para las que no hay fuente en este repo: `EPGP`, `EPGP_DICO`, `Logit_EPGP`, `GES`,
`ID_GES`, `A_EDUF`, `A_EXFP`, `DEN_SEN`, `PROF`, `UNIV`, `INST`, `IDH_DIST`, `PBI_DIST`,
`Logit_PBI_DIST`. La LEYENDA de `data/TESIS_PhD2 - DICOTOMICA.xlsx` (hoja `LEYENDA`) da
una descripción verbal de algunas de ellas; aun así su unidad/rango exacto no está
verificado, por lo que se marcan «definición interna no documentada» y se reporta el
rango/mediana observado como evidencia.

| columna | tipo | significado |
|---|---|---|
| `EPGP` | real (0–1) | Definición interna no documentada. LEYENDA: «Ejecución porcentual del Gasto Público dirigido a los proyectos de inversión». Rango observado 1e-05 a 0,999999; mediana 0,7233. |
| `EPGP_DICO` | entero {0,1} | Definición interna no documentada. LEYENDA: dicha ejecución dicotomizada. Mediana 0 (la mayoría cae en 0). |
| `Logit_EPGP` | real | **logit de `EPGP` = ln(EPGP / (1 − EPGP))** (no es el logaritmo natural a secas: la LEYENDA dice «logaritmo natural de EPGP», lo correcto es el logit). Rango −11,51 a 13,82; mediana 0,96; 0 nulos; 0 infinitos (`EPGP` va de 1e-05 a 0,999999). |
| `Condición` | texto | Categoría «Eficiente» (6.873) / «Ineficiente» (6.263); derivada de `EPGP_DICO`. |
| `GES` | entero {1,2} | Definición interna no documentada. Identificador de gestión (1 = 2015–2018, 2 = 2019–2022). |
| `Gestión` | texto | Etiqueta de gestión: «Gestión 2015 -2018» / «Gestión 2019-2022». |
| `ID_GES` | texto | Definición interna no documentada: concatenación distrito + GES (p. ej. `AsunciónGES001`). |
| `GESTIÓN` | texto | Código de gestión (`GES001`/`GES002`). |
| `UNIV` | entero | Definición interna no documentada. LEYENDA: «Número de Universidades que se encuentran en el distrito»; rango 0–41; mediana 0. |
| `Universidad` | texto | Etiqueta «Si existe»/«No existe» derivada de `UNIV`. |
| `INST` | entero | Definición interna no documentada. LEYENDA: «Número de Institutos que se encuentran en el distrito»; rango 0–606; mediana 8. |
| `Instituto` | texto | Etiqueta «Si existe»/«No existe» derivada de `INST`. |
| `A_EDUF` | entero | Definición interna no documentada. LEYENDA: «Años de educación formal del alcalde distrital». Rango 0–27; mediana 14. |
| `Nivel_Instrucción` | texto | Nivel educativo (7 categorías: Sin estudio, Primaria, Secundaria, Superior técnica, Superior universitaria, Maestro, Doctor); texto, no numérico. |
| `DEN_SEN` | entero | Definición interna no documentada. LEYENDA: «Número de sentencias del alcalde». Rango 0–6; 93,8 % en 0. |
| `Denuncias` | texto | Etiqueta «Si tiene»/«No tiene» derivada de `DEN_SEN`. |
| `GEN` | entero {1,2} | Definición interna no documentada. 1 = Femenino (476 filas), 2 = Masculino (12.660) según la guía de calibración; LEYENDA: «Genero del alcalde (1= femenino, 2 =masculino)». |
| `Género` | texto | Etiqueta de género («Femenino»/«Masculino») derivada de `GEN`. |
| `PROF` | entero | Definición interna no documentada. 1 salud, 2 sociales/derecho, 3 ingeniería, 4 educación, 5 técnica, 6 ninguna (LEYENDA). |
| `Profesión` | texto | Grupo profesional en texto (Salud, Sociales, Ingenierias, Educación, Técnicas, Ninguno). |
| `ZON` | entero {1,2} | Definición interna no documentada. LEYENDA: «Zona a la que pertenece la municipalidad distrital del alcalde (1=rural, 2= urbano)». |
| `Zona` | texto | «Rural» (8.937) / «Urbano» (4.199). |
| `REG` | entero {1,2,3} | Definición interna no documentada. LEYENDA: «Región a la que pertenece la municipalidad distrital del alcalde (1=sierra, 2= selva y 3= costa)». |
| `Región` | texto | «Sierra» (8.208) / «Costa» (3.128) / «Selva» (1.800). |
| `A_EXFP` | entero (con negativos) | Definición interna no documentada. LEYENDA: «Años de experiencia como funcionario público del alcalde distrital». Rango −5 a 22; mediana 2; 111 nulos; 6 negativos (−5 × 1, −2 × 1, −1 × 4) **sin clipear**. |
| `Experiencia` | texto | Etiqueta de experiencia del alcalde (4 categorías: «Media», «Sin experiencia», «baja», «Alta»; capitalización inconsistente en la fuente); texto, no numérico. |
| `EDAD` | entero | Definición interna no documentada. LEYENDA: «Años cumplidos del alcalde distrital». Rango 21–100; mediana 50; 108 nulos. |
| `Etario` | texto | Etiqueta etaria («Jovenes» 21–30, «Adultos» 31–60, «Ancianos» 61–100) derivada de `EDAD`. |
| `IDH_DIST` | real (0–1) | Definición interna no documentada. LEYENDA: «Índice de Desarrollo Humano por distrito». Rango 0,0668–0,8645; mediana 0,3563. |
| `PBI_DIST` | real | Definición interna no documentada. LEYENDA: «Producto Bruto Interno por Distrito». Rango 13.436,94–18.177.301.146,30; mediana 4.667.953,42. |
| `Logit_PBI_DIST` | real | **log10 de `PBI_DIST`**, no un logit (nombre engañoso; verificado: `max |Logit_PBI_DIST − log10(PBI_DIST)| = 8,9e-16`). Rango 4,128–10,260; mediana 6,669; 0 nulos. |

### 2.4 Bloque RENAMU (capacidad administrativa)

Conteos de personal de la municipalidad al 31 de diciembre del año de referencia de la
encuesta (la encuesta del año publica el año anterior). Se une por `anio_referencia` y se
expresa como `anio` calendario. No se imputa nada; los faltantes quedan `NaN`.

| columna | tipo | significado |
|---|---|---|
| `personal_total` | entero | Personal total de la municipalidad (columna fuente P19D_T/P20D_T/P21_T según vintage). 81 nulos (79 en 2022). |
| `personal_directivos` | entero | Personal directivo. 81 nulos. |
| `personal_profesional` | entero | Personal profesional. 81 nulos. |
| `personal_tecnico` | entero | Personal técnico **solo desde 2019** (pregunta del bloque P19); 6.649 nulos (100 % nulo en 2015–2018). |
| `personal_locacion_servicios` | entero | Personal por locación de servicios (bloque «Servicio de terceros» del cuestionario RENAMU). **Solo existe en 2015–2018** (encuestas 2015–2019): 0 nulos en 2015–2018 y **100 % nulo en 2019–2022 = 6.568 nulos**; la encuesta RENAMU 2020 (que alimenta `anio_referencia` 2019) eliminó el bloque de terceros. No imputar. |
| `personal_planilla_homogeneo` | entero | Variable homogénea de planilla construida por el pipeline para comparar 2015–2022; 81 nulos (79 en 2022). Es `personal_total − personal_locacion_servicios` en 2015–2018 (encuestas 2015–2019) y `personal_total` en 2019–2022 (encuestas 2020–2023), donde `personal_locacion_servicios` es 100 % `NaN`. |

### 2.5 Bloque fiscal MEF (nominales, soles)

Montos nominales por año calendario, unidos por `(ubigeo_inei, anio)`. Denominaciones:
PIA = presupuesto inicial de apertura; PIM = presupuesto institucional modificado;
certificado/comprometido/devengado/girado = etapas de ejecución del gasto. RO = Recursos
Ordinarios (fuente `'00'` AND rubro `'1'`); RDR = Recursos Directamente Recaudados
(fuente `'09'` AND rubro `'2'`). Canon = fuente `'18'`; Foncomun = fuente `'07'`.

| columna | tipo | significado |
|---|---|---|
| `pia_total_nom` | real (soles) | PIA total del distrito en el año. Rango 0–4,685e8; mediana 2,22e6. |
| `pim_total_nom` | real (soles) | PIM total. Rango 4,54e5–1,182e9; mediana 6,95e6. |
| `certificado_total_nom` | real (soles) | Monto certificado total. |
| `comprometido_total_nom` | real (soles) | Monto comprometido total. |
| `devengado_total_nom` | real (soles) | Monto devengado total. Rango 2,86e5–5,161e8; mediana 4,94e6. |
| `girado_total_nom` | real (soles) | Monto girado total. |
| `pia_corriente_nom` | real (soles) | PIA de gasto corriente. |
| `pim_corriente_nom` | real (soles) | PIM de gasto corriente. |
| `devengado_corriente_nom` | real (soles) | Devengado corriente. |
| `pia_capital_nom` | real (soles) | PIA de gasto de capital. Rango 0–4,048e8; mediana 8,36e5. |
| `pim_capital_nom` | real (soles) | PIM de gasto de capital. Rango 6,26e4–1,003e9; mediana 4,58e6. |
| `devengado_capital_nom` | real (soles) | Devengado de capital. |
| `pim_canon_nom` | real (soles) | PIM de canon/regalías/renta de aduanas y participaciones. |
| `devengado_canon_nom` | real (soles) | Devengado de canon. |
| `pim_foncomun_nom` | real (soles) | PIM del Fondo de Compensación Municipal. |
| `devengado_foncomun_nom` | real (soles) | Devengado del Foncomun. |
| `pim_ro_nom` | real (soles) | PIM de Recursos Ordinarios (fuente `'00'` AND rubro `'1'`). |
| `devengado_ro_nom` | real (soles) | Devengado de Recursos Ordinarios. |
| `pim_rdr_nom` | real (soles) | PIM de Recursos Directamente Recaudados (fuente `'09'` AND rubro `'2'`). |
| `devengado_rdr_nom` | real (soles) | Devengado de RDR. |
| `exec_rate_capital` | real [0,1] | Tasa de ejecución de capital = `devengado_capital_nom / pim_capital_nom`; NaN si el denominador no es > 0. Rango 0,0085–1; mediana 0,7212. |

### 2.6 Bloque fiscal real (base 2021), ratios y logs

Reales = nominal / IPC × 100, IPC anual base 2021=100 (`config/ipc_peru_anual.csv`).
Ratios: NaN si el denominador no es estrictamente positivo o falta. Logs: `ln(x)` para
`x > 0`, **no** `log1p`; `x ≤ 0` o ausente ⇒ `NaN`.

| columna | tipo | significado |
|---|---|---|
| `pia_total_real` | real (soles 2021) | PIA total deflactado. |
| `pim_total_real` | real (soles 2021) | PIM total deflactado. |
| `devengado_total_real` | real (soles 2021) | Devengado total deflactado. |
| `pia_capital_real` | real (soles 2021) | PIA de capital deflactado. Rango 0–5,467e8; mediana 2,37e6; 5 ceros. |
| `pim_capital_real` | real (soles 2021) | PIM de capital deflactado. Rango 6,63e4–9,297e8; mediana 4,88e6. |
| `devengado_capital_real` | real (soles 2021) | Devengado de capital deflactado. |
| `pim_canon_real` | real (soles 2021) | PIM canon deflactado. |
| `devengado_canon_real` | real (soles 2021) | Devengado canon deflactado. |
| `pim_foncomun_real` | real (soles 2021) | PIM Foncomun deflactado. |
| `devengado_foncomun_real` | real (soles 2021) | Devengado Foncomun deflactado. |
| `pim_ro_real` | real (soles 2021) | PIM Recursos Ordinarios deflactado. |
| `devengado_ro_real` | real (soles 2021) | Devengado Recursos Ordinarios deflactado. |
| `pim_rdr_real` | real (soles 2021) | PIM Recursos Directamente Recaudados deflactado. |
| `devengado_rdr_real` | real (soles 2021) | Devengado RDR deflactado. |
| `pim_to_pia_capital` | ratio | `pim_capital_real / pia_capital_real`; NaN si PIA real ≤ 0 o falta. Rango 0,23–2.919,46; mediana 3,77. |
| `exec_rate_total` | ratio [0,1] | `devengado_total_real / pim_total_real`; NaN si PIM total real ≤ 0 o falta. Rango 0,0558–0,9979. |
| `log_pia_capital_real` | log | `ln(pia_capital_real)`; NaN si ≤ 0. Rango 8,62–19,97; 5 nulos. |
| `log_pim_capital_real` | log | `ln(pim_capital_real)`. Rango 11,10–20,65. |
| `log_devengado_capital_real` | log | `ln(devengado_capital_real)`. Rango 8,76–19,67. |
| `log_pim_to_pia_capital` | log | `ln(pim_capital_real) − ln(pia_capital_real)`, NaN si alguno ≤ 0. Rango −1,454 a 7,979; 5 nulos. |

### 2.7 Columnas `*_t1`: atributo del alcalde en el primer año del mandato

Las 9 columnas `*_t1` se anclan a `term_year == 1` del mismo `(ubigeo_inei, eleccion)` y
se repiten en los 4 años del mandato. Las genera `src/qa_master_panel.py`; **0 nulos y 0
negativos** en las 7 numéricas. Se usan para que el tratamiento no cambie si el atributo
se edita en años posteriores (p. ej. `A_EXFP` o `EDAD` con salto).

| columna | origen | tipo | conteo / nota |
|---|---|---|---|
| `mayor_exp_years_t1` | `A_EXFP` | real | 0 nulos; 0 negativos; rango 0–19; mediana 0; 9.328 filas con 0 |
| `mayor_exp_cat_t1` | `Experiencia` | texto | 4 categorías: `Sin experiencia` 9.328, `Media` 2.548, `Alta` 1.076, **`Baja` 184** (con mayúscula; el `Experiencia` original trae `baja`) |
| `mayor_edu_years_t1` | `A_EDUF` | entero | 0 nulos; rango 0–27; mediana 14 |
| `mayor_edu_cat_t1` | `Nivel_Instrucción` | texto | 7 categorías (Secundaria 4.272; Superior universitaria 3.164; Superior técnica 2.668; Doctor 1.276; Maestro 952; Primaria 684; Sin estudio 120) |
| `mayor_age_t1` | `EDAD` | real | 0 nulos; rango 21–82; mediana 48 |
| `mayor_den_sen_t1` | `DEN_SEN` | entero | 0 nulos; rango 0–6; mediana 0; 7 valores distintos |
| `mayor_prof_t1` | `PROF` | entero | 0 nulos; rango 1–6; mediana 5; 6 valores distintos |
| `mayor_gen_t1` | `GEN` | entero | 0 nulos; 1 = Femenino 476, 2 = Masculino 12.660 |
| `mayor_univ_t1` | `UNIV` | entero | 0 nulos; rango 0–38; mediana 0; 10 valores distintos |

### 2.8 Banderas de calidad: 8 booleanas con conteo exacto

Las banderas se generan en `src/qa_master_panel.py`, **no cambian ninguna variable** y
señalan observaciones para revisión. Todas con 0 nulos.

| bandera | regla | filas `True` | distritos / mandatos |
|---|---|---:|---:|
| `flag_exfp_neg_or_jump` | `A_EXFP < 0` o `diff(A_EXFP) != +1` dentro del mandato | 51 | 30 |
| `flag_exfp_missing_post_t1` | `term_year >= 2` y `A_EXFP` nulo | 111 | 37 |
| `flag_edad_jump` | `diff(EDAD) != +1` dentro del mandato | 69 | 39 |
| `flag_eduf_change` | `A_EDUF` distinto del `A_EDUF` de `term_year == 1` | 1 | 1 (`050902` Belén, 2018) |
| `flag_univ_prof_change` | `UNIV` o `PROF` distinto del `term_year == 1` | 26 | 10 |
| `flag_zon_change` | `ZON` distinto del `term_year == 1` | 7 | 3 |
| `flag_girado_gt_devengado` | `girado_total_nom > devengado_total_nom + 1e-6` | 6 | 6 |
| `flag_renamu_missing` | `personal_planilla_homogeneo` nulo | 81 | 80 (79 en 2022 + 2 en 2019) |

Notas de conteo:

- **`flag_girado_gt_devengado` = 6** filas reales: `040411` 2016 (+80,00), `051011`
  2022 (+7.186,67), `060109` 2015 (+2.138.063,22), `200402` 2020 (+465,00), `210406`
  2022 (+2.936,00), `230104` 2019 (+10,00). Con `>` estricto hay 8 filas, pero 2 son
  artefacto de coma flotante (`021405` 2019 y `090302` 2015, diferencia 1,86e-09); la
  bandera usa tolerancia 1e-6.
- **`flag_exfp_missing_post_t1` = 111 = 37 distritos × 3 años** (2020, 2021, 2022).
- **`flag_renamu_missing` = 81 = 79 filas de 2022 + 2 de 2019**, las mismas celdas que
  `personal_total`/`personal_directivos`/`personal_profesional` nulos.

### 2.9 Alias de comodidad

| columna | regla | verificación |
|---|---|---|
| `log10_pbi_dist` | copia exacta de `Logit_PBI_DIST` (que es `log10(PBI_DIST)`) | `max |alias − log10(PBI_DIST)| = 8,9e-16`; 0 nulos |
| `distrito_label` | `DISTRITOS` con `_` → espacio | 3.424 filas / 375 distritos con `_`; 1.523 etiquetas únicas; `dist_id` y `DISTRITOS` intactos |
| `PROVINCIAS` | copia exacta de `PROVINICIAS` (doble I, nombre original) | `PROVINCIAS.equals(PROVINICIAS)` = `True`; 0 nulos |

Los alias no sustituyen a las columnas originales: `Logit_PBI_DIST`, `DISTRITOS` y
`PROVINICIAS` siguen presentes con sus valores y nombres originales.

---

## 3. `data/interim/mef_fiscal_panel.parquet` — 28.275 × 23

Panel fiscal largo por `(ubigeo_inei, anio)`; años 2012–2026, más amplio que el panel
maestro. Solo nominales + `exec_rate_capital`; los reales, ratios y logs se derivan en
otras tablas (`master_panel` y `rdd_pre_treatment_covariates`).

| columna | tipo | significado |
|---|---|---|
| `ubigeo_inei` | texto 6 dígitos | Código INEI del distrito (leer como `str`). |
| `anio` | entero | Año calendario 2012–2026 (15 años). |
| `pia_total_nom` | real (soles) | PIA total. |
| `pim_total_nom` | real (soles) | PIM total. |
| `certificado_total_nom` | real (soles) | Certificado total. |
| `comprometido_total_nom` | real (soles) | Comprometido total. |
| `devengado_total_nom` | real (soles) | Devengado total. |
| `girado_total_nom` | real (soles) | Girado total. |
| `pia_corriente_nom` | real (soles) | PIA corriente. |
| `pim_corriente_nom` | real (soles) | PIM corriente. |
| `devengado_corriente_nom` | real (soles) | Devengado corriente. |
| `pia_capital_nom` | real (soles) | PIA capital. |
| `pim_capital_nom` | real (soles) | PIM capital. |
| `devengado_capital_nom` | real (soles) | Devengado capital. |
| `pim_canon_nom` | real (soles) | PIM canon (fuente `'18'`). |
| `devengado_canon_nom` | real (soles) | Devengado canon. |
| `pim_foncomun_nom` | real (soles) | PIM Foncomun (fuente `'07'`). |
| `devengado_foncomun_nom` | real (soles) | Devengado Foncomun. |
| `pim_ro_nom` | real (soles) | PIM Recursos Ordinarios (fuente `'00'` AND rubro `'1'`). |
| `devengado_ro_nom` | real (soles) | Devengado Recursos Ordinarios. |
| `pim_rdr_nom` | real (soles) | PIM RDR (fuente `'09'` AND rubro `'2'`). |
| `devengado_rdr_nom` | real (soles) | Devengado RDR. |
| `exec_rate_capital` | ratio [0,1] | Tasa de ejecución de capital; 185 nulos (denominador PIM capital no > 0). |

---

## 4. `data/interim/rdd_pre_treatment_covariates.parquet` — 3.765 × 59

Covariables y deltas **estrictamente anteriores** a las elecciones 2014/2018. Clave
`(ubigeo_inei, eleccion)`; 1.874 filas para 2014 + 1.891 para 2018; 1.891 ubigeos únicos.
Niveles `pre_*`: promedios MEF (2012–2014 o 2015–2018) y RENAMU del año de referencia de
la elección. Deltas `delta_*`: `y1 − y0`.

| columna | tipo | significado |
|---|---|---|
| `ubigeo_inei` | texto 6 dígitos | Código INEI (leer como `str`). |
| `eleccion` | entero | Elección: 2014 o 2018. |
| `periodo_mef` | texto | Ventana MEF usada: `2012-2014` o `2015-2018`. |
| `pre_certificado_total_nom` | real | Promedio MEF de `certificado_total_nom` en la ventana. |
| `pre_comprometido_total_nom` | real | Promedio de comprometido total. |
| `pre_devengado_canon_nom` | real | Promedio devengado canon (nominal). |
| `pre_devengado_canon_real` | real (soles 2021) | Promedio devengado canon real. |
| `pre_devengado_capital_nom` | real | Promedio devengado capital (nominal). |
| `pre_devengado_capital_real` | real (soles 2021) | Promedio devengado capital real. |
| `pre_devengado_corriente_nom` | real | Promedio devengado corriente. |
| `pre_devengado_foncomun_nom` | real | Promedio devengado Foncomun (nominal). |
| `pre_devengado_foncomun_real` | real (soles 2021) | Promedio devengado Foncomun real. |
| `pre_devengado_rdr_nom` | real | Promedio devengado RDR (nominal). |
| `pre_devengado_rdr_real` | real (soles 2021) | Promedio devengado RDR real. |
| `pre_devengado_ro_nom` | real | Promedio devengado RO (nominal). |
| `pre_devengado_ro_real` | real (soles 2021) | Promedio devengado RO real. |
| `pre_devengado_total_nom` | real | Promedio devengado total (nominal). |
| `pre_devengado_total_real` | real (soles 2021) | Promedio devengado total real. |
| `pre_exec_rate_capital` | ratio | Promedio de `exec_rate_capital`; 43 nulos. |
| `pre_exec_rate_total` | ratio | Promedio de `exec_rate_total`; 43 nulos. |
| `pre_girado_total_nom` | real | Promedio girado total. |
| `pre_log_devengado_capital_real` | log | `ln(pre_devengado_capital_real)`; 45 nulos. |
| `pre_log_pia_capital_real` | log | `ln(pre_pia_capital_real)`; 53 nulos. |
| `pre_log_pim_capital_real` | log | `ln(pre_pim_capital_real)`; 43 nulos. |
| `pre_log_pim_to_pia_capital` | log | `ln(pre_pim_capital_real) − ln(pre_pia_capital_real)`; 53 nulos. |
| `pre_pia_capital_nom` | real | Promedio PIA capital (nominal). |
| `pre_pia_capital_real` | real (soles 2021) | Promedio PIA capital real. |
| `pre_pia_corriente_nom` | real | Promedio PIA corriente. |
| `pre_pia_total_nom` | real | Promedio PIA total. |
| `pre_pia_total_real` | real (soles 2021) | Promedio PIA total real. |
| `pre_pim_canon_nom` | real | Promedio PIM canon (nominal). |
| `pre_pim_canon_real` | real (soles 2021) | Promedio PIM canon real. |
| `pre_pim_capital_nom` | real | Promedio PIM capital (nominal). |
| `pre_pim_capital_real` | real (soles 2021) | Promedio PIM capital real. |
| `pre_pim_corriente_nom` | real | Promedio PIM corriente. |
| `pre_pim_foncomun_nom` | real | Promedio PIM Foncomun (nominal). |
| `pre_pim_foncomun_real` | real (soles 2021) | Promedio PIM Foncomun real. |
| `pre_pim_rdr_nom` | real | Promedio PIM RDR (nominal). |
| `pre_pim_rdr_real` | real (soles 2021) | Promedio PIM RDR real. |
| `pre_pim_ro_nom` | real | Promedio PIM RO (nominal). |
| `pre_pim_ro_real` | real (soles 2021) | Promedio PIM RO real. |
| `pre_pim_to_pia_capital` | ratio | Promedio de `pim_to_pia_capital`; 53 nulos. |
| `pre_pim_total_nom` | real | Promedio PIM total (nominal). |
| `pre_pim_total_real` | real (soles 2021) | Promedio PIM total real. |
| `pre_personal_total` | real | RENAMU del año de referencia: personal total; 49 nulos. |
| `pre_personal_directivos` | real | RENAMU: personal directivo; 49 nulos. |
| `pre_personal_profesional` | real | RENAMU: personal profesional; 49 nulos. |
| `pre_personal_tecnico` | real | RENAMU: personal técnico; **3.765 nulos = 100 %** (la pregunta no existe antes de 2019). |
| `pre_personal_locacion_servicios` | real | RENAMU: personal por locación de servicios; 49 nulos. |
| `pre_personal_planilla_homogeneo` | real | RENAMU: planilla homogénea; 49 nulos. |
| `delta_2012_2014_exec_rate_capital` | delta | `exec_rate_capital(2014) − exec_rate_capital(2012)`; 1.927 nulos. |
| `delta_2012_2014_log_pim_capital_real` | delta | Diferencia de extremos de `log_pim_capital_real`; 1.927 nulos. |
| `delta_2012_2014_log_devengado_capital_real` | delta | Diferencia de extremos de log devengado capital; 1.928 nulos. |
| `delta_2012_2014_pim_rdr_real` | delta | Diferencia de extremos de `pim_rdr_real`; 1.891 nulos. |
| `delta_2015_2018_exec_rate_capital` | delta | `exec_rate_capital(2018) − exec_rate_capital(2015)`; 1.912 nulos. |
| `delta_2015_2018_log_pim_capital_real` | delta | Diferencia de extremos de log PIM capital; 1.912 nulos. |
| `delta_2015_2018_log_devengado_capital_real` | delta | Diferencia de extremos de log devengado capital; 1.912 nulos. |
| `delta_2015_2018_pim_rdr_real` | delta | Diferencia de extremos de `pim_rdr_real`; 1.893 nulos. |
| `delta_2014_2018_personal_planilla_homogeneo` | delta | RENAMU 2014→2018 (solo 2018): `personal_planilla_homogeneo(2018) − (2014)`; 1.923 nulos. |

---

## 5. `data/interim/onpe_district_margins.parquet` — 4.940 × 29

Márgenes electorales ONPE por distrito y elección, con identidad JNE del alcalde electo.
Clave `(ubigeo_onpe, anio_eleccion)`; también 0 duplicados por `(ubigeo_inei, anio_eleccion)`.
Años 2010: 1.619, 2014: 1.646, 2018: 1.675.

| columna | tipo | significado |
|---|---|---|
| `ubigeo_onpe` | texto 6 dígitos | Código ONPE/RENIEC (leer como `str`). |
| `anio_eleccion` | entero | Año de la elección: 2010, 2014 o 2018. |
| `departamento` | texto | Departamento. |
| `provincia` | texto | Provincia. |
| `distrito` | texto | Distrito. |
| `partido_1ro` | texto | Agrupación política más votada. |
| `partido_2do` | texto | Agrupación política en segundo lugar. |
| `tipo_agrupacion_1ro` | texto | Categoría de registro del 1.º: {NACIONAL, REGIONAL, PROVINCIAL, DISTRITAL}. |
| `tipo_agrupacion_2do` | texto | Categoría de registro del 2.º: {NACIONAL, REGIONAL, PROVINCIAL, DISTRITAL}. |
| `votos_1ro` | real | Votos del 1.º. |
| `votos_2do` | real | Votos del 2.º. |
| `margin_of_victory` | real [0,1] | `(votos_1ro − votos_2do)/(votos_1ro + votos_2do)`; 13 nulos (12 en 2014 + 1 en 2018, ambos votos en 0). |
| `margin_votes` | real | `votos_1ro − votos_2do` en votos. |
| `ubigeo_inei` | texto 6 dígitos | Código INEI mapeado desde ONPE (leer como `str`). |
| `match_method` | texto | Método de equivalencia ONPE→INEI: `dept+prov+name` (4.880), `override_versionado` (30), `dept+name_unique` (30). |
| `mayor_id` | texto 6 dígitos (DNI) | DNI del alcalde electo según JNE; texto. |
| `mayor_nombres` | texto | Nombres del alcalde electo (JNE). |
| `mayor_apellido_paterno` | texto | Apellido paterno (JNE). |
| `mayor_apellido_materno` | texto | Apellido materno (JNE). |
| `mayor_partido` | texto | Partido del alcalde electo (JNE). |
| `reelected` | booleano | `True` si el mismo DNI ganó dos elecciones en el distrito; 0 casos True en los datos, 1.656 nulos (años 2010 sin JNE). |
| `onpe_jne_match` | booleano | `True` si `partido_1ro` normalizado == `mayor_partido` normalizado (3.277 True, 1.663 False). |
| `onpe_jne_status` | texto | `match` 3.277, `no_jne_year` 1.619, `jne_missing` 37, `mismatch` 7. |
| `exp_winner` | real | Años de experiencia previa del ganador (JNE); **100 % vacío** (4.940 nulos). |
| `exp_runnerup` | real | Años de experiencia previa del 2.º puesto; **100 % vacío** (4.940 nulos). |
| `edu_winner` | real | Años de educación del ganador; **100 % vacío** (4.940 nulos). |
| `edu_runnerup` | real | Años de educación del 2.º puesto; **100 % vacío** (4.940 nulos). |
| `running_var` | real | Variable de corte firmada del RDD de experiencia (`compute_running_var`: +margen si gana el más experimentado, −margen si pierde, NaN si empate/falta); **100 % vacío** (4.940 nulos). |
| `same_party_as_2010` | booleano | `True` si el partido ganador 2014/2018 es el mismo que ganó 2010 en el distrito; 1.619 nulos (solo 2010). |

---

## 6. Nulos conocidos y quiebres estructurales

Los grupos de nulos de abajo son estructurales (definición o vintage de la pregunta) y
no deben tratarse como fallos de ingesta.

### 6.1 RENAMU 2022 y quiebres de pregunta

- **RENAMU 2022: 79 distritos sin dato (4,81 %)** — encuesta 2023, no-respuesta genuina;
  79 de 1.642 (4,8112 %) conservados como `NaN`.
- **`personal_tecnico`: 100 % nulo en 2015–2018** (la pregunta P19 solo existe desde
  la encuesta 2019). En `master_panel` hay **6.649 nulos** en total; por año:
  2015: 1.642, 2016: 1.642, 2017: 1.642, 2018: 1.642, 2019: 2, 2020: 0, 2021: 0,
  2022: 79.
- **`personal_locacion_servicios`: 6.568 nulos**; 100 % nulo en 2019–2022. **Solo
  existe en 2015–2018 en el panel** (encuestas RENAMU 2015–2019); la encuesta RENAMU
  2020, que alimenta `anio_referencia` 2019, eliminó el bloque «Servicio de terceros».
  Por año: 2015–2018: 0; 2019–2022: 1.642 cada uno. El rango de encuestas es 2015–2019,
  que equivale a los años panel 2015–2018.
- **`pre_personal_tecnico`: 3.765 nulos = 100 %** en `rdd_pre_treatment_covariates`
  (misma causa: la pregunta no existe antes de 2019).
- `personal_total`, `personal_directivos`, `personal_profesional`,
  `personal_planilla_homogeneo`: 81 nulos cada una (79 de 2022 + 2 de 2019).
- En `rdd_pre_treatment_covariates`, las demás `pre_personal_*` tienen 49 nulos.

### 6.2 PIA capital = 0 y sus derivadas

- **5 celdas con `pia_capital_real = 0`** en `master_panel` (0,038 % de 13.136).
  En esas celdas `pim_to_pia_capital`, `log_pia_capital_real` y
  `log_pim_to_pia_capital` quedan `NaN` (5 nulos cada una) por la regla de denominador
  y log estrictamente positivos.
- `log_pim_capital_real` y `log_devengado_capital_real`: 0 nulos (`pim_capital_real`
  y `devengado_capital_real` no tienen ceros).

### 6.3 ONPE / JNE (match, mismatch y nulos de identidad)

- **7 `onpe_jne_status == 'mismatch'`** en `onpe_district_margins`: **3 en 2014 +
  4 en 2018** (verificado). En `master_panel` aparecen 28 filas con `mismatch`
  (12 en la elección 2014 + 16 en la 2018) porque el estatus se repite en los 4 años
  del mandato (28 = 7 × 4). Desglose en `onpe_district_margins`:
  `match` 3.277, `no_jne_year` 1.619, `jne_missing` 37, `mismatch` 7.
- **13 nulos en `margin_of_victory`** en `onpe_district_margins` (12 en 2014 + 1 en
  2018; ambos votos son 0 en esas filas, por lo que el denominador es 0).
- **1.656 nulos en `mayor_id`, `mayor_nombres`, `mayor_apellido_paterno`,
  `mayor_apellido_materno`, `mayor_partido` y `reelected`** — todos los años 2010
  (1.619 filas) más los `jne_missing` de 2014/2018 (37 en total: 28 de 2014 + 9 de
  2018). `reelected` es 0 casos `True` (el panel no registra reelección personal).
- `same_party_as_2010`: 1.619 nulos (solo las filas de 2010).

#### Conciliación 4.940 (ONPE) vs 3.284 (panel)

`onpe_district_margins.parquet` tiene **4.940** filas; `master_panel` tiene **3.284
mandatos** (1.642 distritos × 2 elecciones = 6.568 filas de elección, 4 años cada
una):

| origen (`onpe_district_margins`) | filas | desglose |
|---|---:|---|
| elección 2010 | 1.619 | `no_jne_year`; no hay mandato 2010 en el panel |
| elección 2014 | 1.646 | `match` 1.615, `jne_missing` 28, `mismatch` 3 |
| elección 2018 | 1.675 | `match` 1.662, `jne_missing` 9, `mismatch` 4 |
| **total** | **4.940** | |

Los mandatos 2014+2018 de ONPE son 3.321 = `match` 3.277 + `jne_missing` 37 +
`mismatch` 7. El panel tiene **3.284 mandatos**: `match` 3.237, `jne_missing` 37,
`mismatch` 7 y **3 mandatos con `onpe_jne_status` nulo** (`020305` Mirgas, `101107`
Pampamarca, `131005` Mollepata — los tres de la elección 2018, con actas 2018 100 %
anuladas: sin ONPE, así que el estatus queda `NaN` en 2019–2022).

**40 mandatos ONPE no están en el panel INEI** (merma de cobertura por codificación de
ubigeo): **4 en 2014** (`030703`, `050909`, `160801`, `160803`) y **36 en 2018**
(distritos nuevos/recodificados). En el panel ese hueco aparece a la inversa: 12 filas
(3 mandatos × 4 años) con `onpe_jne_status` nulo.

### 6.3.1 `personal_directivos + personal_profesional > personal_planilla_homogeneo`

**2.281 filas** en el panel cumplen `personal_directivos + personal_profesional >
personal_planilla_homogeneo` (34,7 % del total de 13.136; todas en 2015–2018: 641 en
2015, 533 en 2016, 541 en 2017, 566 en 2018). De ellas, **342** tienen
`personal_planilla_homogeneo == 0`. El mínimo implícito
`personal_planilla_homogeneo − (personal_directivos + personal_profesional)` es **−345**.
Además, **52 filas** tienen `personal_directivos + personal_profesional > personal_total`
(inconsistencia del cuestionario RENAMU, no del pipeline). Ningún cálculo del panel
divide por `personal_planilla_homogeneo`: `src/06_rdd_analysis.py` usa
`pre_personal_total` con `between(0,1)`.

### 6.4 CVs del 2.º puesto: 100 % vacíos

- `exp_winner`, `exp_runnerup`, `edu_winner`, `edu_runnerup`, `running_var`:
  **100 % vacíos** en `onpe_district_margins` (4.940 nulos cada una). Los CVs del
  2.º puesto están pendientes de carga manual (ver
  `reports/calibration_30_coding_guide.md` y `src/ingest_rdd_cvs.py`).
- `running_var` se calcula con `compute_running_var` cuando existan
  `exp_winner`/`exp_runnerup`; hoy queda enteramente `NaN`.

### 6.5 MEF: nulos, suma de fuentes y `devengado ≤ pim`

- `exec_rate_capital`: **185 nulos** en `mef_fiscal_panel.parquet` (denominador PIM
  capital no estrictamente positivo).
- **`pim_ro_nom + pim_rdr_nom + pim_canon_nom + pim_foncomun_nom ≤ pim_total_nom`:
  0 violaciones** en las 28.275 filas (máximo ratio de suma sobre total = 1,0).
- **0 celdas con `devengado > pim`** (total y capital); 0 valores negativos en las
  columnas `*_nom` del panel fiscal. El pipeline rellena con 0 los importes ausentes al
  leer el CSV MEF en streaming, así que un 0 (p. ej. `pia_total_nom` mínimo 0) no se
  distingue de un monto no reportado.

### 6.6 EPGP: nulos, negativos sin clipear y texto

- **`A_EXFP`**: 111 nulos y **6 negativos (−5 × 1, −2 × 1, −1 × 4) sin clipear** en
  `master_panel`. Rango completo −5 a 22; mediana 2.
- **`EDAD`**: 108 nulos; rango 21–100; mediana 50.
- **`Nivel_Instrucción` y `Experiencia` son texto**, no numéricas (7 y 4 categorías
  respectivamente); no convertirlas a número.
- `DEN_SEN` 0–6 (93,8 % en 0), `A_EDUF` 0–27, `PROF` 1–6, `GEN` 1–2, `ZON` 1–2,
  `REG` 1–3, `UNIV` 0–41, `INST` 0–606, `IDH_DIST` 0,0668–0,8645, `PBI_DIST`
  13.436,94–18.177.301.146,30, `Logit_PBI_DIST` 4,128–10,260.
- **Definición interna no documentada**: `A_EXFP`, `A_EDUF`, `DEN_SEN`, `PROF`,
  `EPGP`, `EPGP_DICO`, `IDH_DIST`, `PBI_DIST`, `Logit_EPGP`, `Logit_PBI_DIST`,
  `GES`, `ID_GES`, `UNIV`, `INST`. La LEYENDA del Excel fuente
  (`data/TESIS_PhD2 - DICOTOMICA.xlsx`, hoja `LEYENDA`) da la descripción verbal
  citada arriba, pero la unidad/rango exacto del indicador no está verificado en este
  repo; por eso se marcan como definición interna no documentada.

### 6.7 Identificadores como texto

`ubigeo_inei`, `ubigeo_onpe` y `mayor_id` son **texto de 6 dígitos** con ceros a la
izquierda (p. ej. `060803`, `050909`). Leer siempre con `dtype=str`; nunca
convertirlos a número ni abrir el CSV/XLSX con doble clic en Excel (ver
`reports/rdd_collection_readiness.md` §«Regla práctica» y
`reports/calibration_30_coding_guide.md` §1).

### 6.8 Rango útil de cada tipo

- **Nominales (`*_nom`)**: soles nominales del año, sin deflactar; rango observado en
  `master_panel` y `mef_fiscal_panel` (p. ej. `pia_total_nom` 0–4,685e8;
  `pim_total_nom` 4,54e5–1,182e9; `pim_capital_nom` 6,26e4–1,003e9).
- **Reales (`*_real`)**: soles constantes base 2021, `nominal / IPC × 100` con IPC anual
  base 2021=100 (`config/ipc_peru_anual.csv`, 2011–2026); p. ej.
  `pia_capital_real` 0–5,467e8; `pim_capital_real` 6,63e4–9,297e8.
- **Ratios**: `exec_rate_capital` y `exec_rate_total` en [0,1];
  `pim_to_pia_capital` rango 0,23–2.919,46 (mediana 3,77);
  `log_pim_to_pia_capital` = `ln(pim_to_pia_capital)` rango −1,454 a 7,979.
- **Logs (`log_*`)**: `ln(x)` para `x > 0`, `NaN` si `x ≤ 0` o falta; no es `log1p`.
- **Deltas (`delta_*`)**: diferencias de extremos `y1 − y0` del mismo tipo que la
  variable base; `NaN` si falta cualquiera de los dos extremos; sin imputación.

### 6.9 Anomalías del crudo EPGP y cómo se manejan

Todas vienen del Excel fuente `data/TESIS_PhD2 - DICOTOMICA.xlsx` (hoja `DATA`); el
pipeline no transforma ningún valor. Detalle y acciones en
`reports/master_panel_qa_closure.md`.

| anomalía | filas / distritos | causa | manejo |
|---|---:|---|---|
| `A_EXFP < 0` | 6 filas / 5 distritos (`030415` 2022, `050113` 2022, `080504` 2021–2022, `120606` 2022, `140206` 2022) | crudo EPGP | `flag_exfp_neg_or_jump`; sin clipear |
| `A_EXFP` NaN 2020–2022 | 111 filas / 37 distritos (de 2018 con 0 en `A_EXFP`) | crudo EPGP | `flag_exfp_missing_post_t1` |
| `A_EXFP` salto ≠ +1 | 51 filas / 30 mandatos (incluye los 6 negativos) | crudo EPGP | `flag_exfp_neg_or_jump` |
| `EDAD` salto ≠ +1 | 69 filas / 39 mandatos; `021604` Quinuabamba 37→58→79→100 | crudo EPGP | `flag_edad_jump` |
| `A_EDUF` cambia tras t1 | 1 fila / 1 distrito (`050902` Belén 2014: 16→6) | crudo EPGP | `flag_eduf_change` |
| `UNIV` o `PROF` cambian tras t1 | 26 filas / 10 mandatos; `150609` San_Miguel_de_Acos PROF 6→1→6→6 | crudo EPGP | `flag_univ_prof_change` |
| `ZON` cambia tras t1 | 7 filas / 3 mandatos | crudo EPGP | `flag_zon_change` |
| `girado_total_nom > devengado_total_nom` | 6 filas reales (8 aparentes; 2 artefactos 1,86e-09) | definición MEF (regularización de compromisos previos, PIM=0 en esas filas) | `flag_girado_gt_devengado` con tolerancia 1e-6; no es bug de suma |

Sobre `050902` Belén y `150609` San Miguel de Acos: `autoridades_electas_2025.xls`
no registra reemplazo ni vacancia (Belén: 050902 INEI ↔ 051102 ONPE, DNI 28809329;
el mandata 2018 es Leoncio Macedonio Flores, DNI 28246130; San Miguel de Acos:
150609 INEI ↔ 140809 ONPE). Son inconsistencias de la hoja fuente, no del pipeline;
`flag_univ_prof_change` / `flag_eduf_change` las señalan y el panel conserva el valor
original.

### 6.10 Nota metodológica: el salto 2015 vs 2019 en `A_EXFP`

El salto no es del pipeline: en 2015 (elección 2014, `term_year == 1`) la fracción de
**sin experiencia previa** (`A_EXFP == 0`) es 56,8 % (933/1.642; 56,5 % en
`|margin_of_victory| ≤ 0,05`, 204/361) y en 2019 (elección 2018, `term_year == 1`) es
85,2 % (1.399/1.642; 84,5 % en el anillo, 305/361). El archivo
`onpe_district_margins.parquet` registra **0 casos `True` en `reelected`** (3.284
`False` + 1.656 nulos de 2010): ningún alcalde distrital gana 2014 y 2018 en el mismo
distrito (ver `reports/jne_cv_status.md`). El cambio refleja la renovación masiva de
alcaldes en 2018 (casi ningún incumbente se presentó de nuevo) y/o un cambio de
codificación de la experiencia en la fuente, no una corrección del pipeline.

Por eso:

- **Reportar siempre estimaciones separadas por elección** (2014 y 2018) además del
  pooled: la composición de `A_EXFP` cambia entre las dos elecciones.
- Los atributos `*_t1` son los que se anclan a `term_year == 1`; no re-significar
  `A_EXFP`/`EDAD` de años 2–4 como si fueran del alcalde inicial.
- No imputar ni clipear las anomalías de §6.9: las banderas `flag_*` las identifican.


---

## 7. Referencias cruzadas

- `reports/master_panel_audit.md` — cobertura por módulo y año, mapeo elección→mandato.
- `config/rdd_prespec.md` — pre-especificación congelada (outcomes, robustez, inferencia).
- `reports/fase4b_audit.md` — RO/RDR estrictos, logs, deltas, atrición RENAMU.
- `reports/rdd_collection_readiness.md` — lotes RDD, CVs del 2.º puesto y calibración.
- `reports/calibration_30_coding_guide.md` — guía de llenado manual de calibración.
- `reports/database_closure_report.md` — acta de cierre técnico y hashes.
- `reports/master_panel_qa_closure.md` — acta de QA del panel maestro (20 columnas
  nuevas, anomalías y checklist de la carga manual del JNE).
- `src/qa_master_panel.py` — implementación de las 9 columnas `*_t1`, las 8 banderas y
  los 3 alias que añade el panel (documentada en §2.7–§2.9).
