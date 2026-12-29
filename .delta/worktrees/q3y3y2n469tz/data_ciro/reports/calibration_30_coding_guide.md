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
  El validador cuenta `CONCORDANTE` sobre las filas evaluadas
  (`concordancia_epgp_jne` no vacía).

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

Sobre las filas evaluadas (las que tienen `concordancia_epgp_jne` no vacía):

- **≥ 90 % de concordancia (≥ 27/30)**: se confía en EPGP y se recolecta
  **solo el 2.º puesto** (722 registros: anillo `|margen| <= 0.05` en Gate 0,
  2014+2018).
- **< 90 % (≤ 26/30)**: se extrae la **DJHV de ambos candidatos** (1.º y 2.º:
  1.444 registros) y **no se mezclan fuentes**.

El umbral es exactamente 90 % = 27 de 30 (27/30 = 90,0 %). Si queda 1 fila
`NO_EVALUABLE`, la regla se aplica sobre las 29 evaluadas o sobre las 30 según
el `evaluated` que reporte el validador: el validador divide `concordant /
evaluated`, así que documenta cuántas quedaron evaluadas en el reporte.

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
