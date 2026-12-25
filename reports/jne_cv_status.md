# Estado del cruce JNE (Fase 2, `running_var`) — 2026-12-23

## Lo que sí se consiguió

- **JNE Datos Abiertos: `autoridades_electas_2025.xls`** (13-11-2025, 14 MB, 39.342 filas,
  descargado a `data/raw/jne/`). Trae los **alcaldes distritales electos 2014 (1.618) y 2018 (1.666)**
  con `DOCUMENTOIDENTIDAD` (DNI), nombres, partido, UBIGEO (formato RENIEC, mapeado con la
  equivalencia ONPE→INEI), período. Sirve para:
  - `mayor_id` (DNI) y nombre del ganador 2014/2018;
  - verificación cruzada del ganador: la coincidencia partido ONPE vs JNE es **98.3 % (2014) y
    98.6 % (2018)** tras corregir el filtro de `TIPO_AGRUPACION` (bug corregido: incluir
    NACIONAL+REGIONAL+PROVINCIAL+DISTRITAL);
  - `reelected`: ningún alcalde distrital gana 2014 y 2018 en el mismo distrito (no hay
    reelección inmediata; 0 casos, consistente con la regla).
- El archivo **no tiene** años de experiencia ni educación del alcalde.

## Lo que NO se consiguió: CVs (experiencia/educación) 2010/2014/2018

1. **`votoinformado.jne.gob.pe`** (API pública, responde 200): el endpoint
   `/api/v1/candidatos/organizaciones` y `/api/v1/candidatos/hoja-vida/{id}` **solo sirve el
   proceso 2026** (`idProcesoElectoral=126`). No acepta parámetro de año/proceso (probé `anio`,
   `eleccion`, `proceso`, `idProcesoElectoral`: ignorados o 422). No tiene hoja de vida histórica.
2. **`infogob.jne.gob.pe`**: el AJAX `/Eleccion/ListarElecciones` responde
   `{"Estado":"danger","Mensaje":"Lo sentimos. Ocurrió un problema al procesar la información"}` para
   todos los `istrParameters` (probable reCAPTCHA/sesión); la página es JS y no expone JSON.
3. **Datos Abiertos** (JNE): solo publica *Autoridades Electas* y *Autoridades Vigentes*; no hay
   dataset de hojas de vida ni de experiencia de candidatos.
4. **ONPE**: bloquea con 403 este entorno; sus datasets no traen CV (solo votos).
5. `portal.jne.gob.pe` redirige con Incapsula; sin API.

## Consecuencia para Fase 2

- El cruce **ONPE ↔ JNE para identidad del ganador y reelección está hecho** (campos `mayor_id`,
  `mayor_partido`, `reelected` en `data/interim/onpe_district_margins.parquet`).
- **`exp_winner`, `exp_runnerup`, `edu_winner`, `edu_runnerup` y `running_var` siguen NaN**:
  requieren años de experiencia/educación de ambos (ganador y 2.º) para 2014/2018, y no hay fuente
  machine-readable accesible. Para cerrarlo hay que descargar las **hojas de vida del JNE** desde el
  navegador (portal Voto Informado histórico / Infogob) o pedir el archivo al productor, o subir
  el PDF/JSON de CVs a `data/raw/jne/`. El script `src/03_electoral_rdd.py` ya deja las columnas
  listas: si aparece `data/raw/jne/cv_candidatos_municipales_distrital.xlsx` con
  `ubigeo_onpe, anio_eleccion, dni, experiencia_anios, educacion_anios`, se enchufa y se calcula
  `running_var`.


## Cobertura de `autoridades_electas_2025.xls` (punto 4)

- Años electorales presentes: **2014, 2015, 2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2025**.
  **No trae 2002, 2006 ni 2010** (mínimo = 2014).
- Alcaldes distritales: 1.618 (2014), 1.666 (2018); además regidores distritales, alcaldes
  provinciales, consejeros, gobernadores, etc.
- **Cargo electo previo por DNI**: para 2018 se puede ver 3,3 % de los ganadores tuvo cargo electo
  previo en 2014 o 2017 (regidor distrital/provincial, alcalde de otro distrito). Para 2014 **no
  hay años anteriores en el archivo** → no se puede identificar cargo previo con esta fuente.
- No hay años de experiencia ni educación: eso solo viene de las hojas de vida JNE (esquema en
  `config/jne_cv_schema.md`).
