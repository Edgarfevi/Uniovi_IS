# Gemelo digital COFAS: datos, simulación, RFID y agente

Dec 8, 2026

## 1. Cruce de datos: tablas y consultas

La base de datos de la demo tiene 18 tablas y una vista, y está simulada a 180 días, del 26 de agosto de 2026 al 20 de febrero de 2027. Los primeros 90 días son de calentamiento y los 90 siguientes (del 24 de noviembre de 2026 en adelante) son los que se analizan. Solo hay un día real, el 24 de noviembre de 2026: de él salen las paradas, las horas y las farmacias, anonimizadas. En los datos reales no hay cubetas individuales, solo el número previsto por parada, así que los ID de cubeta son simulados.

| Tabla                                                             | Origen                              | Qué contiene                                                                                      | Para qué sirve                |
| ----------------------------------------------------------------- | ----------------------------------- | ------------------------------------------------------------------------------------------------- | ----------------------------- |
| `farmacia` (760)                                                  | real, anonimizada                   | alias, zona, coordenadas aproximadas, si es grande                                                | mapa, zonas                   |
| `transporte` (117)                                                | real, anonimizada                   | reparto, hora de inicio y fin del día real                                                        | perfil horario                |
| `cubeta` (30.000)                                                 | simulado                            | ID de cada cubeta (el de la etiqueta RFID)                                                        | flota                         |
| `parada_dia` (261.078)                                            | simulado, con el día real           | una fila por parada y día: pedido, cargadas, estado, horas                                        | reparto, paradas sin visita   |
| `evento_cubeta` (4,85 M)                                          | simulado, lo que observa el sistema | salida de muelle, entregada, recogida, retorno, lavado, lectura inesperada, con fallos de lectura | trazabilidad y tiempos        |
| `lectura_pda_parada` (234.295)                                    | simulado                            | dos barridos de la PDA por parada: cuántas había, cuántas del pedido, cuántas inesperadas         | entregas, retención, fusiones |
| `confirmacion_voz` (222.565)                                      | simulado                            | lo declarado por voz frente a lo esperado                                                         | desajustes de voz             |
| `inventario_farmacia_dia` (136.800)                               | simulado                            | cubetas que hay en cada farmacia a las 12:00                                                      | ranking de retención          |
| `metricas_dia` (180)                                              | simulado                            | tipo de día, volumen, disponibles, fuera a las 12:00, faltantes                                   | estado de flota               |
| `escenarios` (270) y `escenarios_resumen`                         | simulado                            | los tres escenarios día a día y en resumen                                                        | comparar escenarios           |
| `incidencia_inyectada` (6)                                        | simulado                            | incidencias metidas a propósito                                                                   | evaluar al agente             |
| `asignacion_cubeta` (866.850)                                     | simulado, la verdad                 | recorrido real de cada cubeta (también `v_` en las lecturas)                                      | evaluar, no para la demo      |
| `parametros_simulacion` y `parametros_escenarios`                 | supuestos                           | parámetros de la corrida                                                                          | reproducir y auditar          |
| `diccionario_tablas`, `diccionario_columnas`, `consultas_ejemplo` | documentación                       | qué es cada tabla y columna, y siete consultas probadas                                           | para quien monte la demo      |

El agente de la demo solo debería leer las tablas que el sistema observaría en la realidad (`evento_cubeta`, `lectura_pda_parada`, `parada_dia`, `inventario_farmacia_dia`, `confirmacion_voz`). `asignacion_cubeta` y las columnas que empiezan por `v_` son la verdad de la simulación y sirven para medir si el agente acierta.

**Consultas tipo, una por pregunta**

- **¿Cuántas cubetas están fuera del almacén a las 12:00?** `metricas_dia`: `fuera_12h`, y de ellas `en_farmacia_12h` y `en_furgoneta_12h`.
- **¿Qué paradas no tuvieron visita?** `parada_dia` con `estado = 'no_visitada'`, ordenadas por cubetas previstas.
- **¿Dónde y cuándo se concentra el reparto?** `parada_dia` agrupada por hora de `ts_llegada`, y por zona uniendo con `farmacia`.
- **¿Qué farmacias retienen más cubetas?** `inventario_farmacia_dia` ordenada por `cubetas_en_farmacia_12h`, y `v_retencion_observada` para los días medios.
- **¿Cuánto retiene una farmacia grande frente a una normal?** Media de `retencion_dias_observada` por `farmacia_grande`, sin los días de arranque.
- **¿Hay entregas con incidencia o posibles fusiones?** `lectura_pda_parada` con `incidencia_entrega` o `n_inesperadas > 0`.
- **¿Falta flota?** Filas de `metricas_dia` con `faltante > 0`, y `escenarios` para ver los tres escenarios.

## 2. Criterios de la simulación

Solo una cosa de la simulación tiene base directa en datos reales (las paradas sin visita); el resto son supuestos, y el ciclo medio resultante es consecuencia de ellos, no una medición.

- **Volumen y tipos de día:** el día real (martes 24 de noviembre) se repite escalado según el tipo de día: flojo (10 % de los días, ×0,65), normal (65 %, ×1), alto (17 %, ×1,25) y pico (8 %, ×1,5). Encima va una pauta semanal (lunes y viernes algo más altos, sábado ×0,8, domingo ×0,6), un ruido del 4 % por día, un 15 % de variación por parada y ±20 min por transporte. Todo es supuesto, porque con un solo día real no se puede medir. Salen días de entre unas 1.700 y 10.600 cubetas pedidas.
- **Paradas sin visita:** 10,22 %, calculado del GPS real. Es lo único con base directa.
- **Fusiones:** cerca del 5 % de las paradas visitadas. Supuesto sin datos. En una fusión, una cubeta del pedido se queda en la parada siguiente del mismo transporte. Sin cinta, las cubetas fusionadas o devueltas sin entregar vuelven por el retorno normal y se identifican al leerlas.
- **Retención en la farmacia:** una mezcla. El 15 % se devuelve en 2 a 8 horas. El resto sigue una gamma de media 3 días con tope de 30, y un 3 % de las cubetas tiene una cola larga (mediana de 30 días, tope de 150). Las farmacias grandes (el 5 % con más volumen) multiplican el cuerpo por 4 y la cola por 2, y cada farmacia tiene además su propio hábito. La cubeta se recoge en la siguiente visita de una furgoneta a esa farmacia. Es el supuesto más débil y se podrá medir con las lecturas de la PDA.
- **Lecturas RFID:** 98 % de acierto en los puntos fijos, 97 % por barrido de la PDA (con un reintento) y en la furgoneta, y un 10 % de paradas con alguna lectura fantasma. Supuestos, a calibrar en el piloto.
- **Lavado:** entre 1 y 4 horas, al azar. Supuesto.
- **Voz:** 5 % de error y 5 % sin confirmación. Supuesto.
- **Incidencias inyectadas:** seis, con día y afectado conocidos para medir si el agente las detecta: un pico extraordinario (+70 %), una ruta caída, una farmacia acaparadora, una fusión masiva, un fallo del lector de retorno y un lavado lento.
- **Flota y horizonte:** 30.000 cubetas (supuesto), 180 días con los 90 primeros de calentamiento, y semilla fija para reproducirlo. Con esto, el ciclo medio sale en 2,8, 3,9 y 5,4 días (optimista, base y pesimista). En el base falta flota un día de 90, y en el pesimista faltan unas 81.000 cubetas en 65 días.

**Cómo regenerar los datos (para quien monte la demo)**

El zip de scripts trae `generar_datos.py`, `sim_cofas.py` y dos CSV con el día real ya anonimizado, así que no hace falta ningún dato de COFAS. Hace falta Python con `pandas`, `numpy` y `duckdb`, y tarda menos de un minuto.

1. Descomprimir el zip en una carpeta y abrir una terminal en ella.
2. `python generar_datos.py` crea `cofas_sim.duckdb` con la corrida base. La misma semilla da siempre los mismos datos.
3. Para cambiar el reparto de días: `python generar_datos.py --p-flojo 0.2 --p-alto 0.2 --p-pico 0.1` (el resto de días son normales). También valen `--flota 40000`, `--semilla 7`, `--sin-incidencias` y `--salida otra.duckdb`.
4. El resto de supuestos (retención, fusiones, lecturas, factores de cada tipo de día y de cada día de la semana) están al principio de `sim_cofas.py`.

## 3. Modelos: lo que pide COFAS frente a lo que hay

COFAS quiere un gemelo que simule el impacto de un retraso, cambios de prioridad, comparar rutas y secuencias, e incluso personas en zonas. Hoy solo está hecha la simulación del flujo de cubetas.

- **Hecho:** simulación de flujo de cubetas con tres escenarios (optimista, base y pesimista) y comprobación de flota.
- **Propuesto, sin construir:**
  - Supervivencia (Kaplan-Meier o Cox) para predecir cuánto retiene cada farmacia.
  - Series temporales para el volumen diario y las cubetas disponibles.
  - Reglas más detección de anomalías para incidencias.
  - Simulación de eventos discretos (por ejemplo SimPy) para rutas, secuencias y personas en zonas, que necesita datos que no tenemos.
- **Límite:** sin retornos reales, la precisión de estos modelos solo se puede afirmar cuando entren datos reales. Entrenar con datos simulados solo prueba que el sistema funciona.

## 4. Fases del RFID y dónde van los lectores

El RFID entra por fases, con tres puntos fijos en el almacén y una furgoneta piloto, y las lecturas se filtran antes de guardarse en la base de datos.

**Fases**

1. **Preparación:** confirmar con su IT el sistema y los permisos, y probar etiquetas lavables y la lectura en pila sobre unas 100 cubetas en banco.
2. **Puntos fijos en almacén:**
   - Portal en el **muelle de salida**, con 2 antenas para saber la dirección.
   - Lector en la **entrada y salida del túnel de lavado**.
   - Portal en la **entrada de retornos**, antes de la cámara.
3. **PDA del repartidor con lector UHF de mano:** al entrar en la farmacia, el repartidor hace un barrido y la PDA detecta las cubetas que hay dentro. Sirve para confirmar las que entrega y contar las vacías que se lleva o que se quedan.
4. **Furgoneta piloto:** un lector con antenas en el interior y la puerta trasera. Detecta presencia, y la ubicación sale de cruzar con el GPS.
5. **Ampliación** según resultados.

Dentro de la farmacia no hay lectores fijos, solo el de la PDA del repartidor, que puede captar cubetas de pilas cercanas, así que su potencia se ajusta en el piloto. El contenido de las cubetas (blísteres con aluminio, líquidos) suele empeorar la lectura, así que la posición de la etiqueta se prueba en el banco. Sin cinta, las cubetas que los repartidores abren y mezclan se detectan como incidencia: no se leen al volver o llegan con el pedido cambiado.

**Cómo se interpreta una lectura**

Una tabla lector, antena y dirección dice qué evento es, y una máquina de estados (preparación, muelle, reparto, farmacia, retorno, lavado, disponible) valida el orden.

**Filtro antes de guardar**

1. Lista blanca de etiquetas: descartar las que no sean de cubetas.
2. Agrupar lecturas repetidas de la misma cubeta en el mismo lector.
3. Descartar lecturas fantasma, las de cubetas que pasan por la zona de al lado.
4. Calcular la dirección con las dos antenas.
5. Asignar el contexto: el sitio del lector da el tipo de evento.
6. Validar el orden de estados: si salta uno, se guarda como excepción.
7. Contar contra lo esperado: si el pedido llevaba 6 y se leen 5, incidencia.
8. Dar a cada evento un identificador único para no duplicar.

Lo que pasa se guarda en `evento_cubeta` con origen RFID y se cruza con `parada_dia` y el GPS por transporte y hora.

La lectura de la PDA en la farmacia guarda cuántas cubetas había en el momento de la visita. Eso mide directamente cuánto retiene cada farmacia, que es lo que hoy solo se supone en la simulación.

**La PDA en la farmacia: cómo se lee**

Cuando el GPS detecta que el repartidor ha llegado (el mismo radio de 100 m que ya usamos), la PDA le avisa y hace dos barridos de unos 5 segundos cada uno.

1. **Barrido 1, antes de entregar:** apunta a la zona donde se dejan las cubetas. Anota cuáles ya estaban en la farmacia.
2. **Entrega** de las cubetas del pedido.
3. **Barrido 2, al terminar:** ahora deberían aparecer también las que ha dejado.
4. La PDA envía las dos listas con la parada y la hora.

Si se quiere algo más simple vale solo el barrido 2, pero se pierde la foto de lo que había antes.

El sistema ya sabe qué cubetas cargó el repartidor para esa parada, porque se vinculan al pedido en el muelle. Compara eso con las dos listas:

| Qué ve la PDA                                                                 | Cómo se interpreta                                                                              | Evento                |
| ----------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------- | --------------------- |
| Todas las cubetas del pedido en el barrido 2                                  | Entrega confirmada                                                                              | entregada             |
| Falta alguna del pedido                                                       | No se confirma el pedido. Se repite el barrido antes de dar incidencia                          | incidencia de entrega |
| Cubetas en el barrido 1 que no son de este pedido                             | Estaban en la farmacia de antes. Su retención es la hora actual menos la de su entrega anterior | retenida              |
| Cubetas del barrido 1 que ya no están en el 2 y luego se leen en la furgoneta | Se las lleva el repartidor                                                                      | recogida              |
| Una cubeta de otra farmacia o de otro pedido                                  | Puede ser una fusión o una lectura de la pila de al lado. Se marca, no se da por buena          | inesperada            |

Ver es fiable, no ver no lo es: una cubeta tapada en una pila o junto a metal puede no leerse. Por eso "no aparece" no prueba que no esté, y las recogidas se confirman con el lector de la furgoneta, no solo porque desaparezcan del barrido.

Para dar una cubeta por presente pediríamos un mínimo de lecturas (por ejemplo 3, a calibrar en el piloto). Solo cuentan las lecturas hechas con la furgoneta dentro del radio de la parada, y se descartan las cubetas cuyo último sitio conocido es otra farmacia lejana.

Las inesperadas son un detector de fusiones que hoy no tenemos: si una cubeta del pedido de la farmacia A aparece en la B, alguien las ha mezclado.

## 5. El agente

El agente no vigila los datos: responde preguntas y explica incidencias usando consultas cerradas sobre la base de datos, siempre indicando si la cifra es real, derivada o simulada.

**Implementado en el dashboard Streamlit**

- El asistente de datos consulta estados de cubetas, escenarios, farmacias y furgonetas mediante herramientas fijas de solo lectura.
- No permite SQL libre ni consulta `asignacion_cubeta` o columnas `v_`.
- Funciona con respuestas locales para preguntas frecuentes; para lenguaje natural usa un proveedor compatible con OpenAI configurado fuera del repositorio mediante variables de entorno.
- El dashboard etiqueta la información como simulada y distingue lecturas RFID de métricas derivadas.

**Pendiente para una puesta en producción**

- Confirmar qué proveedor de IA está aprobado para procesar los datos.
- Crear el monitor de incidencias, el canal de alertas y el registro de actividad.
- Preparar un conjunto de preguntas con respuesta conocida para evaluar el agente.

**Cómo funciona**

Salta una regla, o alguien pregunta; el agente llama a las herramientas, lee los resultados y responde con la cifra, su origen (real, derivado o simulado) y una explicación.

**Restricciones**

- Solo lectura, sin escribir en SAP ni en ninguna base.
- Sin SQL libre, solo las herramientas.
- Toda cifra sale de una herramienta y lleva su etiqueta de origen.
- Ve alias y agregados, nunca códigos reales ni GPS en bruto.
- No da previsiones sin marcarlas como simuladas.
- Si no sabe, lo dice.
- Límite de acciones por incidencia, para controlar el coste.
- La decisión operativa la toma una persona.
- Antes de nada, decidir qué proveedor de IA procesa los datos.

## 6. MCP y opciones del agente para enseñar a COFAS

Hay cuatro formas de montar el agente y la elección depende de lo que confirme el IT de COFAS. MCP es una toma estándar que define cómo un agente descubre y usa herramientas y datos (la BD, SAP, lo que sea), igual para cualquier modelo. Crear uno propio no es obligatorio, pero sirve para que las mismas herramientas valgan si se cambia de modelo o de agente.

| Opción                                         | Qué es                                                                                         | A favor                                | En contra                                          |
| ---------------------------------------------- | ---------------------------------------------------------------------------------------------- | -------------------------------------- | -------------------------------------------------- |
| **C. Agente sobre nuestra BD de trazabilidad** | El agente consulta una BD de eventos propia, y SAP se conecta después con eventos ya validados | Arranca ya con lo que hay, no toca SAP | La integración con SAP queda para una segunda fase |

**Fuentes:** [SAP API Policy overview](https://assets.dm.ux.sap.com/sap-user-groups/pdfs/260530_sap_api_policy_overview.pdf), [Third-Party MCP Access to SAP Solutions](https://architecture.learning.sap.com/docs/ref-arch/137800).
