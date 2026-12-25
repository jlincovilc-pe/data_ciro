# Versiones de rdrobust — corte 2026-12-23

- Version instalada y usada por `src/06_rdd_analysis.py`: **rdrobust 2.0.0**, verificada localmente con `importlib.metadata.version("rdrobust")`.
- Version disponible en PyPI a la fecha de corte: **2.1.4**.
- Decision: **no actualizar** en esta etapa. El piloto y las pruebas conservan la version 2.0.0 para no mezclar cambios numericos de software con los ajustes de muestra y documentacion.
- No se afirma equivalencia numerica entre 2.0.0 y 2.1.4 ni se ejecuto una comparacion entre versiones. Cualquier actualizacion futura debe registrarse aparte y regenerar pruebas y reportes.
- Decision: **frozen `rdrobust 2.0.0` until `v1.0-2015-2022` closes**; no se mezclan versiones de `rdrobust` entre corridas. Cualquier upgrade posterior debe documentarse aparte y regenerar tests y reportes.
