# Plataforma Analítica & IA

Aplicación multipágina en Streamlit para explorar operaciones, gestionar una base de
conocimiento local y consultar un asistente con herramientas conectadas a SQLite.

## Requisitos

- Python 3.10 o posterior
- Dependencias de `requirements.txt`
- Una clave de una API compatible con OpenAI para habilitar respuestas generales en lenguaje natural y Function Calling

## Puesta en marcha

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
streamlit run app.py
```

La aplicación inicia automáticamente la base de datos `data/app_database.db` y añade
datos de demostración si las tablas están vacías. Sin una clave, el chatbot entra en
modo local, que solo responde a intenciones analíticas y búsquedas internas limitadas;
las preguntas generales requieren un proveedor de IA configurado.

Para conectar un proveedor compatible, configura `OPENAI_API_KEY`, `OPENAI_BASE_URL`
y `OPENAI_MODEL` en `.env`. El endpoint predeterminado es OpenAI; para otros
proveedores, establece la URL base y el identificador de modelo que correspondan.

## Páginas

- **Dashboard:** filtros compartidos, indicadores, gráficos y operaciones recientes.
- **Asistente IA:** consultas analíticas y búsqueda de protocolos con skills.
- **Base de Datos:** operaciones, documentación, esquema y recuentos.
