"""Rutas estimadas de furgonetas y mapa interactivo de farmacias."""

from datetime import datetime, time, timedelta

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from cofas_twin.data import operations_adapter

st.title("Furgonetas y farmacias")
st.caption(
    "Rutas y paradas simuladas. El marcador de furgoneta avanza por el tramo "
    "estimado entre farmacias según la hora seleccionada; no hay GPS en tiempo real."
)


@st.cache_data(ttl=600, show_spinner=False)
def _load_stops(day: str):
    return operations_adapter.load_stops(day)


@st.cache_data(ttl=600, show_spinner=False)
def _load_pharmacies(day: str):
    return operations_adapter.load_pharmacies(day)


try:
    first_day, last_day = operations_adapter.load_analysis_period()
except FileNotFoundError as error:
    st.error(str(error))
    st.stop()

selected_day = st.date_input(
    "Día",
    value=last_day.date(),
    min_value=first_day.date(),
    max_value=last_day.date(),
)
day = selected_day.isoformat()
stops = _load_stops(day)
if stops.empty:
    st.info("No hay paradas para el día seleccionado.")
    st.stop()

as_of = st.slider(
    "Hora de simulación · mueve el control para avanzar la furgoneta",
    min_value=datetime.combine(selected_day, time.min),
    max_value=datetime.combine(selected_day, time(23, 55)),
    value=datetime.combine(selected_day, time(12, 0)),
    step=timedelta(minutes=1),
    format="HH:mm",
    key=f"route-time-{day}",
)
fleet = operations_adapter.summarize_fleet(stops, as_of)
st.subheader("Estado de las furgonetas")
st.dataframe(
    fleet.rename(
        columns={
            "id_transporte": "Furgoneta",
            "reparto": "Reparto",
            "estado_actual": "Estado",
            "ubicacion_estimada": "Última ubicación",
            "destino": "Destino",
            "paradas": "Paradas",
            "paradas_no_visitadas": "No visitadas",
            "cubetas_previstas": "Cubetas previstas",
            "cubetas_asignadas": "Cubetas asignadas",
        }
    ),
    hide_index=True,
    width="stretch",
)

transport_ids = fleet["id_transporte"].tolist()
positions = {
    transport_id: operations_adapter.estimate_transport_position(
        stops[stops["id_transporte"] == transport_id], as_of
    )
    for transport_id in transport_ids
}
default_transport = next(
    (transport_id for transport_id in transport_ids if positions[transport_id]),
    transport_ids[0],
)
selected_transport = st.selectbox(
    "Ver ruta de la furgoneta",
    transport_ids,
    index=transport_ids.index(default_transport),
    key="selected_transport",
    help="Se prioriza una furgoneta con posición estimable a la hora seleccionada.",
)
route = stops[stops["id_transporte"] == selected_transport].sort_values(
    ["orden"], kind="stable"
)
vehicle_position = positions[selected_transport]
selected_fleet = fleet[fleet["id_transporte"] == selected_transport].iloc[0]
st.write(
    f"**{selected_transport} · {selected_fleet['reparto']}** — "
    f"{selected_fleet['estado_actual']}. "
    f"Última ubicación conocida: {selected_fleet['ubicacion_estimada']}. "
    f"Destino estimado: {selected_fleet['destino']}."
)

route_points = route.dropna(subset=["latitud_aprox", "longitud_aprox"]).sort_values(
    ["orden"], kind="stable"
)
if route_points.empty:
    st.info("No hay coordenadas de farmacias para dibujar esta ruta.")
else:
    route_map = px.scatter_map(
        route_points,
        lat="latitud_aprox",
        lon="longitud_aprox",
        hover_name="cod_farmacia",
        hover_data={
            "orden": True,
            "estado": True,
            "cubetas_previstas": True,
            "cubetas_asignadas": True,
            "latitud_aprox": False,
            "longitud_aprox": False,
        },
        zoom=8,
        center={
            "lat": float(route_points["latitud_aprox"].mean()),
            "lon": float(route_points["longitud_aprox"].mean()),
        },
        map_style="carto-positron",
        height=480,
        title=f"Ruta estimada · {selected_transport}",
    )
    route_map.update_layout(
        margin={"r": 0, "t": 45, "l": 0, "b": 0},
    )
    route_map.add_trace(
        go.Scattermap(
            lat=route_points["latitud_aprox"],
            lon=route_points["longitud_aprox"],
            mode="lines",
            line={"width": 2, "color": "#2563eb"},
            name="Orden de paradas",
            hoverinfo="skip",
        )
    )
    destination = selected_fleet["destino"]
    destination_point = route_points[
        route_points["cod_farmacia"] == destination
    ]
    if not destination_point.empty:
        route_map.add_trace(
            go.Scattermap(
                lat=destination_point["latitud_aprox"],
                lon=destination_point["longitud_aprox"],
                mode="markers",
                marker={"size": 16, "color": "#dc2626"},
                name="Destino estimado",
                text=destination_point["cod_farmacia"],
                hoverinfo="text",
            )
        )
    if vehicle_position is not None:
        route_map.add_trace(
            go.Scattermap(
                lat=[vehicle_position["latitud_aprox"]],
                lon=[vehicle_position["longitud_aprox"]],
                mode="markers",
                marker={"size": 28, "color": "#7c3aed", "symbol": "car"},
                name="Furgoneta · ubicación estimada",
                customdata=[
                    [
                        vehicle_position["estado"],
                        vehicle_position["origen"],
                        vehicle_position["destino"],
                        vehicle_position["progreso"],
                    ]
                ],
                hovertemplate=(
                    f"{selected_transport}<br>%{{customdata[0]}}"
                    "<br>Desde %{customdata[1]} hasta %{customdata[2]}"
                    "<br>Progreso estimado: %{customdata[3]:.0%}<extra></extra>"
                ),
            )
        )
    st.plotly_chart(route_map, width="stretch")
    if vehicle_position is None:
        st.info(
            "No se puede ubicar la furgoneta en este momento: la BD no aporta "
            "coordenadas del almacén ni GPS entre paradas."
        )
    else:
        st.success(
            f"🚚 {selected_transport}: {vehicle_position['estado']} · "
            f"{vehicle_position['origen']} → {vehicle_position['destino']} · "
            f"{vehicle_position['progreso']:.0%} del tramo."
        )

st.caption(
    "La posición se estima en línea recta entre coordenadas de farmacias y avanza "
    "con la hora seleccionada; no es GPS ni sigue las carreteras. Las coordenadas "
    "de farmacias están redondeadas aproximadamente a 1 km."
)

st.subheader("Farmacias · cubetas a las 12:00")
pharmacies = _load_pharmacies(day)
pharmacies["tamano_marcador"] = pharmacies["cubetas_en_farmacia_12h"] + 1
pharmacy_map = px.scatter_map(
    pharmacies,
    lat="latitud_aprox",
    lon="longitud_aprox",
    size="tamano_marcador",
    color="cubetas_en_farmacia_12h",
    color_continuous_scale="YlOrRd",
    hover_name="cod_farmacia",
    hover_data={
        "zona": True,
        "cubetas_en_farmacia_12h": True,
        "farmacia_grande": True,
        "tamano_marcador": False,
        "latitud_aprox": False,
        "longitud_aprox": False,
    },
    labels={"cubetas_en_farmacia_12h": "Cubetas (simuladas)"},
    zoom=7,
    center={
        "lat": float(pharmacies["latitud_aprox"].mean()),
        "lon": float(pharmacies["longitud_aprox"].mean()),
    },
    map_style="carto-positron",
    height=520,
    title="Pulsa una farmacia para consultar sus cubetas",
)
pharmacy_map.update_layout(
    margin={"r": 0, "t": 45, "l": 0, "b": 0},
)
selection = st.plotly_chart(
    pharmacy_map,
    key="farmacia_map",
    on_select="rerun",
    selection_mode="points",
    width="stretch",
)
selected_code = st.session_state.get("selected_pharmacy")
if selection.selection.points:
    point_index = selection.selection.points[-1].get("point_index")
    if point_index is not None and 0 <= point_index < len(pharmacies):
        selected_code = str(pharmacies.iloc[point_index]["cod_farmacia"])
        st.session_state["selected_pharmacy"] = selected_code

if not selected_code or selected_code not in set(pharmacies["cod_farmacia"]):
    selected_code = str(pharmacies.iloc[0]["cod_farmacia"])
selected_code = st.selectbox(
    "O selecciona una farmacia",
    pharmacies["cod_farmacia"].tolist(),
    index=pharmacies["cod_farmacia"].tolist().index(selected_code),
)
st.session_state["selected_pharmacy"] = selected_code
pharmacy = pharmacies[pharmacies["cod_farmacia"] == selected_code].iloc[0]
pharmacy_stops = stops[stops["cod_farmacia"] == selected_code]
details = st.columns(4)
details[0].metric("Farmacia", selected_code)
details[1].metric("Zona", pharmacy["zona"])
details[2].metric(
    "Cubetas en farmacia a las 12:00",
    f"{int(pharmacy['cubetas_en_farmacia_12h']):,}",
)
details[3].metric(
    "Cubetas asignadas hoy",
    f"{int(pharmacy_stops['cubetas_asignadas'].sum()):,}",
)
st.caption(
    "La cantidad en farmacia procede de inventario_farmacia_dia, una fotografía "
    "simulada a las 12:00; no es un recuento RFID en tiempo real."
)
