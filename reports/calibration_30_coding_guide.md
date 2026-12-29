# Guía práctica: calibración manual de 30 ganadores (EPGP vs. JNE)

Objetivo: verificar, antes de cualquier recolección masiva, si las columnas de
hoja de vida del ganador que ya trae Gate 0 (EPGP) coinciden con la Hoja de Vida
(DJHV) publicada por el JNE. Esta calibración decide qué se recolecta después
(ver §4).

Archivo de trabajo:
`data/interim/rdd_collection/calibration_sample_30_winners.csv`
(30 filas: 15 de `anio_eleccion` 2014 y 15 de 2018, 5 por tercil de
`margin_of_victory`; semilla de muestreo 20261223).

Validador: `src/check_calibration.py` (NO `validate_calibration.py`, que no
existe en este repo). Uso:

```
python src/check_calibration.py
python src/check_calibration.py --export-templates   # reconstruye los XLSX desde export_rdd_collection.py
```

Sale con código 0 si no hay errores de identificadores/formato y reporta la
decisión congelada (§4).

---

## 1. Abrir el CSV en modo Texto (preservar ceros a la izquierda del UBIGEO)

`ubigeo_inei` y `ubigeo_onpe` son códigos de 6 dígitos con ceros a la izquierda
(p. ej. `060803`, `060804`). En Excel se pierden y se vuelven 60803.

- **Excel (España/LatAm)**: Datos → Obtener datos → Desde un archivo → Desde
  texto/CSV; en la ventana de importación, con origen 65001: UTF-8, selecciona
  `ubigeo_inei` y `ubigeo_onpe` y elige tipo **Texto**; o bien importa y luego
  re-formatea. No uses doble clic.
- **LibreOffice Calc**: en la ventana "Importar", marca esos dos campos como
  **Texto** en la lista de columnas.
- **Lo más seguro**: abrir con un editor de texto o con Python leyendo todo como
  texto (`pd.read_csv(..., dtype=str, keep_default_na=False)`), como hace
  `src/check_calibration.py`; nunca conviertas los códigos a número.

No edites las columnas de origen (`anio_eleccion`, `ubigeo_inei`,
`ubigeo_onpe`, `distrito`, `provincia`, `departamento`, `margin_of_victory`,
`partido_1ro`, `mayor_id`, `mayor_nombres`, `mayor_apellido_paterno`,
`mayor_apellido_materno`, `A_EXFP`, `A_EDUF`, `EDAD`); solo rellena las cuatro
columnas manuales:
`jne_exp_winner_manual`, `jne_edu_winner_manual`, `jne_djhv_url`,
`concordancia_epgp_jne`.

## 2. Qué contrastar en `plataformahistorico.jne.gob.pe`

Portal: `https://plataformahistorico.jne.gob.pe/` (HTTP 200; es HTML con
formularios, no hay API JSON pública). Módulos útiles: **Autoridades
Proclamadas** (`/OrganizacionesPoliticas/AutoridadesProclamadas`),
**Buscar Candidato**, **Hoja de Vida de Candidatos**; también Infogob y Voto
Informado enlazan hojas de vida. `plataformaelectoral.jne.gob.pe` está protegido
por Incapsula + reCAPTCHA + Turnstile: úsalo solo con navegador normal, sin
automatización.

Para cada fila, busca al candidato por distrito/provincia/departamento y
`mayor_nombres` + `mayor_apellido_paterno` + `mayor_apellido_materno` (verifica
también `mayor_id` si el portal lo muestra) y anota de la DJHV:

- `jne_exp_winner_manual`: años de **experiencia** del candidato (solo el
  valor de la Hoja de Vida; no lo infieras).
- `jne_edu_winner_manual`: **años de educación** (o el nivel, con la
  equivalencia que permita la propia DJHV).
- `jne_djhv_url`: URL exacta de la hoja de vida consultada (o el identificador
  de expediente si el portal no ofrece URL directa).
- `concordancia_epgp_jne`: uno de
  `CONCORDANTE` | `DISCORDANTE_EXPERIENCIA` | `DISCORDANTE_EDUCACION` |
  `NO_EVALUABLE`. Usa `NO_EVALUABLE` si la DJHV no está publicada o no da la
  información; **no rellenes con una suposición**.
  El validador reporta cuatro conteos sobre el denominador fijo de 30: concordantes,
  discordantes, `NO_EVALUABLE` y vacías (celdas sin diligenciar). El dominio válido de
  la columna es: vacío, `CONCORDANTE`, `DISCORDANTE_EXPERIENCIA`,
  `DISCORDANTE_EDUCACION`, `NO_EVALUABLE`.

### Las 8 columnas EPGP que ya trae Gate 0 (para comparar)

| columna | qué mide (según la fuente del libro) | rango observado | nota de codificación |
|---|---|---|---|
| `A_EXFP` | años de experiencia previa como funcionario público al ingresar | −5 a 22; mediana 2 | entera; 6 negativos en el panel (-5, -2, -1) sin clipear; `Experiencia` mapea ≤0→"Sin experiencia", 1→"baja", 2–5→"Media", 6–22→"Alta" |
| `A_EDUF` | años de educación formal | 0 a 27; mediana 14 | entera; coincide con `Nivel_Instrucción` (0 sin estudio; 11 secundaria; 14 superior técnica; 16 superior universitaria; 18 maestro; 19–27 doctor) |
| `EDAD` | años cumplidos al ingreso | 21 a 100; mediana 50 | derivada de `Etario` (Jovenes 21–30, Adultos 31–60, Ancianos 61–100) |
| `DEN_SEN` | número de sentencias | 0 a 6; 93,8 % en 0 | la fuente advierte que puede mezclar denuncias y sentencias |
| `GEN` | sexo | 1, 2 | **1 = Femenino (476 filas), 2 = Masculino (12.660)**; no es "1=mujer/hombre" obvio |
| `PROF` | grupo profesional | 1 a 6 | nominal: 1 salud, 2 sociales/derecho, 3 ingenierías, 4 educación, 5 técnicas, 6 ninguno |
| `Experiencia` | etiqueta de texto de la experiencia | 4 categorías | 'Media', 'Sin experiencia', 'baja', 'Alta' (capitalización inconsistente en la fuente) |
| `Nivel_Instrucción` | nivel educativo de texto | 7 categorías | 'Sin estudio', 'Primaria', 'Secundaria', 'Superior técnica', 'Superior universitaria', 'Maestro', 'Doctor' |

**Ojo con definiciones no documentadas**: la unidad exacta y la regla interna
con la que la fuente EPGP asignó `A_EXFP` (incluso los negativos) y `DEN_SEN`
no están documentadas de forma independiente; `A_EXFP` no se clipea en
`master_panel.parquet` (el clipeo de `io_panel.py` es otra ruta). Al comparar,
contrasta el **valor** de la DJHV contra el valor EPGP, y cuando no sepas la
equivalencia exacta (p. ej. "años de educación" vs. nivel), **marca
`NO_EVALUABLE`**, no adivines.

Las 9 columnas `*_t1` del panel (`mayor_exp_years_t1`, `mayor_exp_cat_t1`,
`mayor_edu_years_t1`, `mayor_edu_cat_t1`, `mayor_age_t1`, `mayor_den_sen_t1`,
`mayor_prof_t1`, `mayor_gen_t1`, `mayor_univ_t1`) son la versión anclada al primer año
del mandato (`term_year == 1`); úsalas como referencia cuando compares, porque
`A_EXFP`/`EDAD`/`A_EDUF`/`PROF`/`UNIV` pueden cambiar en años posteriores (ver
`reports/master_panel_qa_closure.md`). En particular, `mayor_exp_cat_t1` anuncia
`Baja` con mayúscula (184 filas), mientras que `Experiencia` de la fuente trae
`baja` en minúscula.

Nota RENAMU: `personal_locacion_servicios` solo existe en **2015–2018** (encuestas
RENAMU 2015–2019; 2020+ es `NaN`), y `personal_planilla_homogeneo` es
`personal_total − personal_locacion_servicios` en 2015–2018 y `personal_total` en
2019–2022.

**Anomalías de la fuente que señalan las banderas `flag_*`** (no corregidas en el
panel porque vienen del Excel fuente, hoja `DATA`): `A_EXFP < 0` (6 filas / 5
distritos); `A_EXFP` NaN tras `term_year == 1` (111 filas / 37 distritos);
`A_EXFP` diff ≠ +1 (51 filas / 30 mandatos); `EDAD` diff ≠ +1 (69 filas / 39
mandatos); `A_EDUF` cambia tras t1 (1 fila, `050902` Belén); `UNIV` o `PROF` cambian
tras t1 (26 filas / 10 mandatos); `ZON` cambia tras t1 (7 filas / 3 mandatos).
`flag_girado_gt_devengado` marca las 6 filas reales de `girado_total_nom >
devengado_total_nom` (definición MEF, no bug) y `flag_renamu_missing` los 81 nulos de
`personal_planilla_homogeneo`.

## 3. Cómo llenar (ejemplo de fila)

| anio_eleccion | ubigeo_inei | mayor_nombres | A_EXFP | A_EDUF | jne_exp_winner_manual | jne_edu_winner_manual | jne_djhv_url | concordancia_epgp_jne |
|---|---|---|---|---|---|---|---|---|
| 2014 | 060803 | ANTONIO | 4.0 | 6 | 4 | 6 | `https://...` | CONCORDANTE |

Reglas de llenado:
- `jne_exp_winner_manual` / `jne_edu_winner_manual`: el número tal como lo da la
  DJHV (texto o número; el validador no convierte los códigos UBIGEO, pero sí
  acepta valores numéricos aqui).
- Si `A_EXFP` EPGP es 0 y la DJHV dice "no registra experiencia", es
  `CONCORDANTE` (0 años).
- Si EPGP dice 4 y la DJHV dice 2 → `DISCORDANTE_EXPERIENCIA`.
- No dejes filas en blanco sin motivo: una fila con `NO_EVALUABLE` es información
  válida y se excluye del denominador de la concordancia.

## 4. Regla de decisión congelada (`src/check_calibration.py`)

La regla se evalúa siempre sobre el **denominador fijo 30**, con cuatro conteos:
`concordantes`, `discordantes`, `NO_EVALUABLE` y vacías (celdas sin diligenciar). El
denominador **no** cambia por la cobertura: una fila en blanco o `NO_EVALUABLE` cuenta
como 0 en el numerador y mantiene el 30.

- **`concordantes >= 27`** → **`USAR_EPGP_GANADOR_Y_RECOLECTAR_SOLO_2DO`**: se confía en
  EPGP y se recolecta **solo el 2.º puesto** (722 registros: anillo `|margen| <= 0.05`
  en Gate 0, 2014+2018).
- **`concordantes + NO_EVALUABLE + vacías < 27`** →
  **`NO_MEZCLAR_FUENTES_RECOLECTAR_1RO_Y_2DO`**: la concordancia no puede llegar a 90 %;
  se extrae la **DJHV de ambos candidatos** (1.º y 2.º: 1.444 registros) y **no se
  mezclan fuentes**.
- **resto** → **`PENDIENTE`** (aún puede alcanzarse 27/30; con celdas vacías el mensaje
  indica `evaluados N/30` y denominador fijo 30).

Ejemplos: 27 concordantes + 3 `NO_EVALUABLE` → `USAR_EPGP_GANADOR_Y_RECOLECTAR_SOLO_2DO`;
25 concordantes + 1 `NO_EVALUABLE` + 4 discordantes →
`NO_MEZCLAR_FUENTES_RECOLECTAR_1RO_Y_2DO`; 26 concordantes + 2 `NO_EVALUABLE` + 2
discordantes → `PENDIENTE`.

El umbral es exactamente 90 % = 27 de 30 (27/30 = 90,0 %). Esta regla sustituye a la
versión anterior (que dividía `CONCORDANTE` entre las filas evaluadas);
`config/rdd_prespec.md` no cambia. Documenta siempre cuántas filas quedaron evaluadas,
`NO_EVALUABLE` y vacías en el reporte.

## 5. Antes de cerrar la calibración

1. Rellena las 4 columnas manuales en `calibration_sample_30_winners.csv`.
2. Corre `python src/check_calibration.py` y revisa que no haya errores de
   formato en `ubigeo_inei`/`ubigeo_onpe` (6 dígitos) y en
   `targets_lote1_bw05.csv`.
3. Guarda el reporte de salida (cópialo a `reports/` o a un archivo dentro de
   `data/interim/rdd_collection/`, que está gitignored) — no edites el CSV con
   Python para "cuadrar" la decisión.
4. La decisión pasa a `reports/rdd_collection_readiness.md` y a la recolección.
   Hasta entonces, la calibración queda **PENDIENTE** y no se recolecta nada
   masivo.
