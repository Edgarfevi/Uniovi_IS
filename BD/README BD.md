# BD: datos simulados del gemelo de procesos COFAS

Base de datos simulada de cubetas, lecturas RFID, PDA e incidencias, para montar la demo del agente.
Parte de un único día real (24-nov-2026, anonimizado) y genera 180 días: 90 de calentamiento y 90 de análisis.


## Qué hay en esta carpeta

| Fichero               | Para qué sirve                                                             |
| --------------------- | -------------------------------------------------------------------------- |
| `generar_datos.py`    | Crea la base de datos (`cofas_sim.duckdb`)                                 |
| `sim_cofas.py`        | La simulación. Los supuestos están al principio del fichero (`P0` y `ESC`) |
| `patron_dia_real.csv` | Paradas y horas del día real, con farmacias y transportes anonimizados     |
| `farmacias.csv`       | Zona y coordenadas aproximadas (1 km) de cada farmacia                     |
| `read_db.ipynb`       | Notebook para abrir la base y comprobar que se ha generado bien            |
| `docs/`               | Documentación del proyecto y diagrama del modelo relacional                |
| `.gitignore`          | Evita que se suba la base de datos (se regenera con el script)             |

La base de datos no se sube al repo (pesa más de 100 MB). Se regenera con el script.

## Cómo usarlo

Hace falta Python 3 con `pandas`, `numpy` y `duckdb`:

```
pip install pandas numpy duckdb
python generar_datos.py
```

Tarda menos de un minuto y crea `cofas_sim.duckdb`. Con la misma semilla salen siempre los mismos datos.
Si todo va bien, la última línea es:

```
Listo: cofas_sim.duckdb (105 MB) | 866,850 asignaciones, 4,850,104 eventos, 261,078 paradas, 234,295 lecturas PDA
```

### Opciones

```
python generar_datos.py --p-flojo 0.2 --p-alto 0.2 --p-pico 0.1   # más días flojos, altos y pico (el resto, normales)
python generar_datos.py --flota 40000                              # cambia el tamaño de la flota
python generar_datos.py --semilla 7                                # otra tanda de datos
python generar_datos.py --sin-incidencias                          # sin las 6 incidencias inyectadas
python generar_datos.py --salida otra.duckdb                       # otro nombre de salida
```

## Comprobar que todo ha ido bien

En la carpeta hay un notebook, `read_db.ipynb`, que abre la base, muestra el diccionario de tablas y ejecuta las consultas de ejemplo. Sirve para verificar que `generar_datos.py` ha funcionado y para ver rápido qué hay dentro.

Pasos:

1. Genera la base: `python generar_datos.py`
2. Abre `read_db.ipynb` (VS Code, Jupyter o similar) y ejecuta todas las celdas.

Si todo ha ido bien, `escenarios_resumen` devuelve tres filas con ciclo medio de 2,8 / 3,89 / 5,41 días (optimista, base, pesimista), y `metricas_dia` muestra seis tipos de día, de flojo a pico_extraordinario. La simulación usa una semilla fija, así que debería salir igual en cualquier máquina.


También se abre con DBeaver o con el programa de línea de comandos de DuckDB.
Dentro de la base están `diccionario_tablas`, `diccionario_columnas` y `consultas_ejemplo`.

## Qué debe leer el agente de la demo

- **Sí:** `evento_cubeta`, `lectura_pda_parada`, `parada_dia`, `inventario_farmacia_dia`, `confirmacion_voz`, `metricas_dia`, `farmacia`, `transporte`.
- **No (solo para evaluar):** `asignacion_cubeta`, las columnas que empiezan por `v_` e `incidencia_inyectada`. Son la verdad de la simulación, para medir si el agente acierta.

## Aviso

Todo lo simulado sale de supuestos, no de mediciones. Solo hay un día real, así que los tipos de día, la pauta semanal,
la retención en las farmacias y los fallos de lectura son supuestos a revisar cuando haya datos reales.
`patron_dia_real.csv` contiene el reparto real de ese día (anonimizado): mantener el repo privado.
