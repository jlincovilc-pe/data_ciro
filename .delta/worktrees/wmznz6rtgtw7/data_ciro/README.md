# Data y reconstrucción del paper de experiencia municipal

Esta carpeta contiene dos formatos/versiones del manuscrito *Mayoral Experience or Municipal Capacity? Negative-Outcome Evidence on Municipal Budget Execution in Peru*: `EoG_latex_source.pdf` y `JPBAFM_manuscript_anonymized.docx`. No son dos estudios independientes.

## Contenido incorporado

- `data/TESIS_PhD2 - DICOTOMICA.xlsx`: copia del Excel recibido que ya estaba en el expediente de verificación. Se conserva sin modificar.
- `dataset_description.md`: estructura, variables, flujo muestral, procedencia declarada y limitaciones conocidas.
- `code/io_panel.py`: cargador/transformaciones heredados del paquete de insumos; crea la clave territorial y variables analíticas.
- `code/reconstruct_results.py`: reconstrucción nueva de los análisis que se pueden identificar desde el PDF y el Excel. **No es el código original del paper.**
- `requirements.txt`: dependencias y versiones del entorno documentado para el paquete analítico relacionado.
- `results/`: destino separado para las salidas nuevas; no contiene resultados generados en esta sesión.

## Ejecución

Desde `data_ciro/`:

```bash
python3 code/reconstruct_results.py
```

Se leen el Excel de `data/` y los scripts de `code/`. Los CSV y el manifiesto se escriben en `results/`; no se modifican el Excel ni los manuscritos. Para seleccionar otras rutas:

```bash
python3 code/reconstruct_results.py --input data/TESIS_PhD2\ -\ DICOTOMICA.xlsx --output-dir results
```

Revisa primero `results/reconstruction_coverage.csv` y `results/published_benchmark_comparison.csv`. El primero separa resultados reconstruidos, aproximados y no reproducibles con los insumos conservados. El segundo compara algunas cifras del PDF con las estimaciones calculadas; una coincidencia no valida las fuentes ni las definiciones.

## Límite de reproducibilidad

El expediente no conserva el pipeline que produjo `data_ciro`. La corrida final archivada y su código se refieren al paper anterior de `DEN_SEN`/`EPGP`; no deben presentarse como código fuente de este manuscrito. La reconstrucción cubre las descriptivas, estimadores lineales de panel y controles negativos para los cuales hay datos y especificación suficiente. No inventa la implementación de causal forest, IV/Conley, bootstrap original, ajustes completos de sensibilidad, o controles de PIM/transferencias que no están en el libro.

Las definiciones de `EPGP`, `DEN_SEN`, PBI y otras variables continúan sujetas a las reservas de procedencia documentadas en el expediente. El hash solo identifica el archivo copiado; no certifica sus constructos ni valida las conclusiones del manuscrito.
