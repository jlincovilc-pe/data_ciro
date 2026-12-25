# Plan del proyecto — panel municipal Perú (Tesis Ciro)

Referencia: panel distrital 2015–2022 (1.642 distritos × 8 años = 13.136 filas,
97 columnas, sin duplicados distrito-año; `data/processed/master_panel.parquet`).
El plan separa una **Etapa 1** ya cubierta por los datos que existen y una **Etapa 2** de
extensión al ciclo reciente (2022–2026) que exige fuentes nuevas.

## Etapa 1 — 2015–2022 (cerrar antes de extender)

**Regla:** congelar la versión **`v1.0-2015-2022`** antes de iniciar la Etapa 2. La
Etapa 1 no se mezcla con 2023–2026; cualquier añadido posterior va en un panel aparte
que se concilia contra la versión congelada.

### Activos ya construidos

| módulo | fuente | filas | estado |
|---|---|---:|---|
| `master_panel` | MEF + ONPE + JNE + EPGP + RENAMU + IPC | 13136 | cerrado, 0 duplicados |
| `mef_fiscal_panel` | ZIP MEF 2012–2026 | 28275 | 2012–2022 cubre deltas pre-elección |
| `rdd_pre_treatment_covariates` | MEF + ONPE + RENAMU | — | deltas pre-elección 2014/2018 |
| `onpe_district_margins` | ONPE 2010/2014/2018 | — | márgenes y mismatch ONPE–JNE |
| `renamu_capacity` | RENAMU 2015–2023 (ref. 2014–2022) | — | `personal_planilla_homogeneo` |

### Cifras de cierre de la Etapa 1

- RO: 28275 celdas, 0 negativos, `devengado <= pim` 28275/28275, `PIM > 0` 28032; RDR:
  0 negativos, 28275/28275, `PIM > 0` 27914 (`mef_fiscal_panel`, 28275 filas, 23 columnas).
- Logs: `pia_capital_real` 5 ceros (0.038063 %), `pim_capital_real` 0,
  `devengado_capital_real` 0; `log(x)` para `x > 0`, NaN si `<= 0`.
- Atrición RENAMU 2022: 79/1642 faltantes (4.8112 %), Lima 35/160 (21.875 %).
- Deltas pre-elección: 2014 válidos 1838/1874 (98.079 %) y 2018 1853/1891 (97.990 %);
  `pim_rdr_real` 100 % en 2014; `personal_planilla_homogeneo` 1842 (97.409 %).
- Ganadores EPGP: las 8 covariables al 100 % en 361 + 361 distritos con `|margen| <= 0.05`;
  `mayor_id` 360/361 (2014), 359/361 (2018), 719/722 pooled (99.5845 %); partido 714/719
  (99.3046 %).

### Pendiente bloqueante de la Etapa 1

- **CVs del JNE** para `exp_winner`, `exp_runnerup`, `edu_winner`, `edu_runnerup`
  (`running_var` firmado). Hoy 0 non-null; ver `reports/jne_cv_status.md`
  y `config/jne_cv_schema.md`. Sin esto, solo corre el piloto `incumbent_party`
  (`reports/rdd_pilot_summary.md`).

  - **Jerarquía definitiva de recolección (con definición congelada en
    `config/rdd_prespec.md`):** (1) *principal* — revisión manual dirigida en navegador:
    `calibration_sample_30_winners` (30 ganadores) y luego `targets_lote1_bw05` (722
    distritos, **ordenados desde el empate hacia afuera**, `targets_lote1_bw05_sorted.xlsx`
    con `priority_rank` 1..722); lote 2 solo si `h_MSE` queda truncado en `0.05`. (2)
    *secundaria* — respaldos sin esperar SAIP: descarga puntual de *Autoridades Electas*
    (INFOgob / Datos Abiertos) para experiencia electa previa y correo académico opcional
    a Héctor Paredes. (3) *terciaria / fuera del camino crítico* — carta formal SAIP al
    JNE (probabilidad baja/nula de entrega completa; no se espera respuesta ni bloquea el
    cronograma). Corte de calibración: `>= 90 %` (`>= 27/30`) -> solo 2.º puesto (722);
    `< 90 %` (`<= 26/30`) -> 1.º y 2.º puesto (1.444), sin mezclar fuentes; ver
    `reports/rdd_collection_readiness.md`.
  - **Regla práctica:** abrir CSV/XLSX con UBIGEO y `mayor_id` en modo **Texto** (6
    dígitos con ceros iniciales); `src/check_calibration.py` lee con `dtype=str` y las
    plantillas `.xlsx` usan formato `@`.
- Congelar el hash de la versión `v1.0-2015-2022` (CSV + parquet) y registrar
  fecha de corte.

## Etapa 2 — extensión al ciclo reciente (2022–2026)

| fuente nueva | contenido | para qué | estado |
|---|---|---|---|
| **ONPE 2022** | elecciones municipales distritales 2022 | nuevo ciclo electoral (2023–2026) | a integrar |
| **MEF 2023–2025/2026** | 4 años fiscales adicionales ya cargados en `mef_fiscal_panel` (2012–2026) | outcomes y deltas del ciclo nuevo | datos presentes; falta panel y cruce |
| **JNE autoridades** | `autoridades_electas_2025.xls` / `autoridades_electas_2026.xls` (en `data/raw/jne/`) | alcaldes electos del ciclo y `mayor_id` | archivos ya descargados |
| **RENAMU 2024–2025/2026** | encuestas recientes | capacidad administrativa del ciclo nuevo | a descargar |
| **OECE / OCDS** | contrataciones públicas abiertas | desenlaces de mecanismo (gasto) | a definir |

### Criterios de la Etapa 2

1. Estructura de panel **idéntica** a la Etapa 1 (mismas columnas, misma llave
   `ubigeo_inei` × `anio`); el panel 2015–2022 no se reescribe.
2. Años nuevos en archivos separados (`panel_ext_2023_2026.parquet`) con el mismo esquema y
   una columna `origen`/`vintage`.
3. Cada fuente nueva: `data/raw/<fuente>/` con URL, fecha y hash; `code/ingest_<fuente>.py`
   versionado; validación de cardinalidad `many_to_one`.
4. Antes de cualquier modelo nuevo se repiten los chequeos de validez de la Etapa 1
   (balance, densidad, atrición RENAMU, cobertura EPGP) sobre el ciclo 2022–2026.
