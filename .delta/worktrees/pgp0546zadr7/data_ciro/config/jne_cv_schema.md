# Esquema esperado: `data/raw/jne/cv_candidatos_municipales_distrital.xlsx`

Cuando se deposite este archivo, `src/03_electoral_rdd.py` lo usará para rellenar
`exp_winner`, `exp_runnerup`, `edu_winner`, `edu_runnerup` y derivar `running_var`.

## Columnas obligatorias (una fila por candidato)

| columna | tipo | descripción |
|---|---|---|
| `ubigeo_onpe` | str(6) | código ONPE/RENIEC del distrito (mismo que `onpe_district_margins.ubigeo_onpe`) |
| `anio_eleccion` | int | 2014 o 2018 |
| `dni` | str | DNI del candidato (ver `mayor_id` en autoridades electas) |
| `cargo` | str | `ALCALDE DISTRITAL` (solo alcaldes distritales en elección; excluir tachados/renunciantes) |
| `posicion` | int | 1 = ganador, 2 = 2.º lugar (ranking ONPE de la lista) |
| `experiencia_anios` | float | años de experiencia previa en gestión pública (JNE hoja de vida) |
| `educacion_anios` | float | años de educación formal |
| `edad` | float | edad al postular (opcional) |
| `genero` | str | F/M (opcional) |
| `fuente_cv` | str | URL/archivo de la hoja de vida JNE |

## Reglas de cruce

- Llave: `(ubigeo_onpe, anio_eleccion, dni)` → se normaliza a `ubigeo_inei` con
  `data/raw/ubigeo/ubigeo_reniec_inei_equivalencia.csv` (mismo mapa que ONPE).
- `exp_winner = experiencia_anios` de la fila con `posicion=1`, `exp_runnerup` de `posicion=2`.
- Solo candidatos a `ALCALDE DISTRITAL` que llegaron a elección (estado INSCRITO).
- Si el matching fuzzy < 95 % → `reports/manual_review_matches.csv`, NO se une automáticamente.
- Si una fila no se cruza, las columnas quedan NaN (nunca 0).

## `running_var` (definición implementada en `compute_running_var`)

```
if exp_winner > exp_runnerup: running_var =  margin_of_victory   # ganó el más experimentado
if exp_winner < exp_runnerup: running_var = -margin_of_victory   # perdió el más experimentado
else (empate o exp faltante): running_var = NaN
```

Donde `margin_of_victory = (votos_1ro - votos_2do) / (votos_1ro + votos_2do) ∈ [0,1]`.
