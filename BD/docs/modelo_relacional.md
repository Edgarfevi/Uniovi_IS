# Modelo relacional de la base de datos simulada COFAS

Versión para la base `cofas_sim.duckdb` (generada con `generar_datos.py`). GitHub dibuja el diagrama directamente.

Cada atributo lleva su origen:
- **real**: sale del día real del 24-nov-2026 (anonimizado).
- **simulado**: generado por la simulación.
- **observado**: lo que vería el sistema con los lectores RFID, la PDA y la voz (con fallos de lectura).
- **verdad**: lo que ocurrió de verdad en la simulación. Solo para evaluar al agente, no para alimentar la demo.

```mermaid
erDiagram
  TRANSPORTE ||--o{ PARADA_DIA : "hace"
  FARMACIA ||--o{ PARADA_DIA : "recibe"
  PARADA_DIA ||--o{ ASIGNACION_CUBETA : "destino"
  CUBETA ||--o{ ASIGNACION_CUBETA : "se carga"
  CUBETA ||--o{ EVENTO_CUBETA : "genera"
  PARADA_DIA ||--o{ EVENTO_CUBETA : "ocurre en"
  PARADA_DIA ||--o| LECTURA_PDA_PARADA : "se lee"
  PARADA_DIA ||--o| CONFIRMACION_VOZ : "se confirma"
  FARMACIA ||--o{ INVENTARIO_FARMACIA_DIA : "retiene"
  FARMACIA {
    string cod_farmacia PK "real, alias"
    string zona "real"
    float latitud_aprox "real"
    float longitud_aprox "real"
    boolean farmacia_grande "real"
  }
  TRANSPORTE {
    string id_transporte PK "real, alias"
    string reparto "real"
    timestamp ts_inicio "real"
    timestamp ts_fin "real"
  }
  PARADA_DIA {
    int id_parada PK "simulado"
    int dia_sim "simulado"
    string id_transporte FK "simulado"
    string cod_farmacia FK "simulado"
    int orden "simulado"
    int cubetas_previstas "simulado"
    int cubetas_asignadas "simulado"
    string estado "entregada, fusionada, no_visitada"
    timestamp ts_llegada "simulado"
    timestamp ts_salida "simulado"
  }
  CUBETA {
    int cubeta_id PK "simulado"
  }
  ASIGNACION_CUBETA {
    int cubeta_id PK,FK "verdad"
    int dia_carga PK "verdad"
    int id_parada FK "verdad"
    string cod_farmacia_real FK "verdad"
    boolean cubeta_fusionada "verdad"
    timestamp ts_entrega "verdad"
    timestamp ts_recogida "verdad"
    timestamp ts_retorno_almacen "verdad"
    float retencion_dias "verdad"
  }
  EVENTO_CUBETA {
    timestamp ts "observado"
    int cubeta_id FK "observado"
    int dia_carga "observado"
    string tipo_evento "observado"
    string lector "observado"
    int id_parada FK "observado"
  }
  LECTURA_PDA_PARADA {
    int id_parada PK,FK "observado"
    int n_pedido "observado"
    int n_b1_leidas "observado"
    int n_b2_pedido_leidas "observado"
    int n_inesperadas "observado"
    boolean entrega_confirmada "observado"
    boolean incidencia_entrega "observado"
  }
  CONFIRMACION_VOZ {
    int id_parada PK,FK "observado"
    timestamp ts "observado"
    int n_declaradas "observado"
    int n_esperadas "observado"
    boolean coincide "observado"
  }
  INVENTARIO_FARMACIA_DIA {
    int dia_sim PK "verdad"
    string cod_farmacia PK,FK "verdad"
    int cubetas_en_farmacia_12h "verdad"
  }
  METRICAS_DIA {
    int dia_sim PK "simulado"
    string tipo_dia "simulado"
    int pedidas "simulado"
    int faltante "simulado"
    int disponibles_inicio "simulado"
    int fuera_12h "simulado"
  }
  INCIDENCIA_INYECTADA {
    string tipo "verdad"
    int dia_sim_inicio "verdad"
    int dia_sim_fin "verdad"
    string afectado "verdad"
  }
```

## Notas

- Se muestran solo las columnas principales. La lista completa está en las tablas `diccionario_tablas` y `diccionario_columnas` de la base.
- `escenarios`, `escenarios_resumen`, `parametros_simulacion` y `parametros_escenarios` no se dibujan porque no se unen con ninguna otra tabla.
- La vista `v_retencion_observada` calcula la retención solo con los eventos `entregada` y `recogida` de `evento_cubeta`.
- Ya no hay cinta, ni tabla de rutas, ni GPS en bruto: la base de la demo no los incluye.
