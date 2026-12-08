"""Genera la base de datos simulada del gemelo de procesos COFAS (cubetas, RFID, PDA, incidencias).

Uso (necesita python3 con pandas, numpy y duckdb; pip install pandas numpy duckdb):
    python generar_datos.py                                  # corrida base, crea cofas_sim.duckdb
    python generar_datos.py --salida demo.duckdb --semilla 7
    python generar_datos.py --p-flojo 0.2 --p-alto 0.2 --p-pico 0.1   # mas dias flojos, altos y pico (el resto son normales)
    python generar_datos.py --flota 40000 --sin-incidencias

Los parametros del resto de la simulacion (retencion, fusiones, lecturas...) estan en P0 y ESC dentro de sim_cofas.py.
Tarda menos de un minuto. La misma semilla da siempre los mismos datos.
"""

import sys, os, json, argparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pandas as pd, numpy as np, duckdb
import sim_cofas as sv

ap = argparse.ArgumentParser(description="Genera la BD simulada de cubetas COFAS")
ap.add_argument("--patron", default=os.path.join(HERE, "patron_dia_real.csv"))
ap.add_argument("--farmacias", default=os.path.join(HERE, "farmacias.csv"))
ap.add_argument("--salida", default="cofas_sim.duckdb")
ap.add_argument("--flota", type=int, default=sv.P0["flota"])
ap.add_argument("--semilla", type=int, default=sv.P0["semilla"])
ap.add_argument("--p-flojo", type=float, default=sv.P0["tipos_dia"]["flojo"][0])
ap.add_argument("--p-alto", type=float, default=sv.P0["tipos_dia"]["alto"][0])
ap.add_argument("--p-pico", type=float, default=sv.P0["tipos_dia"]["pico"][0])
ap.add_argument("--sin-incidencias", action="store_true")
args = ap.parse_args()
if args.p_flojo + args.p_alto + args.p_pico > 1:
    sys.exit("Las probabilidades de dia flojo, alto y pico no pueden sumar mas de 1")

DB = args.salida
if os.path.exists(DB):
    os.remove(DB)
R = sv.load_patron(args.patron)
tf, tr, farm, pidx, big, vol, p_nv = R
base_over = dict(flota=args.flota, semilla=args.semilla)
td = dict(sv.P0["tipos_dia"])
td["flojo"] = (args.p_flojo, td["flojo"][1])
td["alto"] = (args.p_alto, td["alto"][1])
td["pico"] = (args.p_pico, td["pico"][1])
td["normal"] = (1 - args.p_flojo - args.p_alto - args.p_pico, td["normal"][1])
base_over["tipos_dia"] = td
BASE_REAL = sv.BASE_REAL
BASE_SIM = BASE_REAL - pd.Timedelta(days=sv.P0["arranque"])
ts = lambda h: BASE_SIM + pd.to_timedelta(np.asarray(h, dtype=float), unit="h")
day0 = BASE_SIM.normalize()
alias_f = {c: c for c in farm}
alias_t = {t: t for t in tr.id_transporte}

# ---- escenarios (sin incidencias inyectadas: comparan solo parametros) ----
esc_rows = []
esc_res = []
par_rows = []
for nm, ov in sv.ESC.items():
    P = dict(sv.P0)
    P.update(base_over)
    P.update(ov)
    r = sv.simulate(P, R, inc_on=False, full=False)
    M = r["M"]
    M = M[M.dia_sim > P["arranque"]].copy()
    M["escenario"] = nm
    M["fecha"] = day0 + pd.to_timedelta(M.dia_sim - 1, unit="D")
    esc_rows.append(M)
    esc_res.append(
        dict(
            escenario=nm,
            ciclo_medio_d=round(r["ciclo"], 2),
            ciclo_p50_d=round(r["ciclo_p50"], 2),
            ciclo_p95_d=round(r["ciclo_p95"], 2),
            cubetas_faltantes=r["faltante"],
            dias_con_falta=r["dias_falta"],
            disponibles_medio=int(M.disponibles_inicio.mean()),
            fuera_12h_medio=int(M.fuera_12h.mean()),
        )
    )
    for k in [
        "cuerpo_media_d",
        "p_cola",
        "p_fusion",
        "p_lect_fijo",
        "p_lect_barrido",
        "p_lect_furgo",
        "lam_fantasma",
    ]:
        par_rows.append((nm, k, str(P[k])))
ESCN = pd.concat(esc_rows, ignore_index=True)[
    [
        "dia_sim",
        "fecha",
        "escenario",
        "tipo_dia",
        "factor_volumen",
        "pedidas",
        "asignadas",
        "faltante",
        "disponibles_inicio",
        "fuera_12h",
        "en_farmacia_12h",
        "en_furgoneta_12h",
    ]
]
ESCR = pd.DataFrame(esc_res)

# ---- corrida completa: base (con incidencias inyectadas salvo --sin-incidencias) ----
P = dict(sv.P0)
P.update(base_over)
res = sv.simulate(P, R, inc_on=not args.sin_incidencias, full=True)
P = res["P"]
A = res["A"]
S = res["S"]
M = res["M"]
DR = res["DR"]
fallo = res["fallo"]
rng = np.random.default_rng(P["semilla"] + 1)
N = len(A["sid"])
sid = A["sid"]
ent = A["ent_sid"]
Sest = S.cod_estado.values
Sh_ini = S.h_ini.values
Sh_ll = S.h_lleg.values
Sh_sa = S.h_sal.values
Sp = S.p.values
Strans = S.id_transporte.values
HEND = P["dias"] * 24.0
deliv = ent >= 0
pl = P["p_lect_barrido"]
p2 = 1 - (1 - pl) ** 2

# lecturas observadas por cubeta (con fallos de lectura)
r_mue = rng.random(N) < P["p_lect_fijo"]
r_ent = deliv & ~A["fus"] & (rng.random(N) < p2)
r_ine = deliv & A["fus"] & (rng.random(N) < p2)
hasp = A["pick_sid"] >= 0
r_rec = hasp & (rng.random(N) < P["p_lect_furgo"])
retok = A["h_ret"] < 1e8
r_ret = retok & (rng.random(N) < P["p_lect_fijo"])
r_lav = retok & (rng.random(N) < P["p_lect_fijo"])
if fallo is not None:
    fd, fa, fb = fallo
    o0 = (fd - 1) * 24.0
    r_ret &= ~((A["h_ret"] >= o0 + fa) & (A["h_ret"] < o0 + fb))
ret_tr_sid = np.where(hasp, A["pick_sid"], sid)


def ev(tipo, lector, m, h, psid):
    h = np.asarray(h)[m]
    return pd.DataFrame(
        dict(
            dia_carga=A["dia"][m],
            cubeta_id=A["cubeta_id"][m],
            tipo_evento=tipo,
            lector=lector,
            ts_h=h,
            id_parada=psid[m],
        )
    )


E = [
    ev(
        "salida_muelle",
        "portal_muelle",
        r_mue,
        Sh_ini[sid] - rng.uniform(0.05, 0.25, N),
        sid,
    ),
    ev("entregada", "pda", r_ent, np.where(deliv, A["h_ent"], 0), sid),
    ev(
        "lectura_inesperada",
        "pda",
        r_ine,
        np.where(deliv, A["h_ent"], 0),
        np.maximum(ent, 0),
    ),
    ev(
        "recogida",
        "furgoneta",
        r_rec,
        np.where(hasp, A["h_pick"], 0) + 0.03,
        np.maximum(A["pick_sid"], 0),
    ),
    ev("retorno_almacen", "portal_retorno", r_ret, A["h_ret"], ret_tr_sid),
    ev(
        "lavado_entrada",
        "tunel_entrada",
        r_lav,
        A["h_ret"] + rng.uniform(0.1, 0.4, N),
        ret_tr_sid,
    ),
    ev(
        "lavado_salida",
        "tunel_salida",
        r_lav,
        np.where(retok, A["h_ready"], 0),
        ret_tr_sid,
    ),
]
EV = pd.concat(E, ignore_index=True)
EV = EV[EV.ts_h <= HEND].copy()
EV["id_transporte"] = Strans[EV.id_parada.values]
EV["ts"] = ts(EV.ts_h.values)
EV["origen"] = "simulado"
EV = EV.drop(columns="ts_h").sort_values(["ts", "cubeta_id"]).reset_index(drop=True)
EV = EV[
    [
        "ts",
        "cubeta_id",
        "tipo_evento",
        "lector",
        "id_parada",
        "id_transporte",
        "dia_carga",
        "origen",
    ]
]

# ---- lectura de la PDA por parada (dos barridos) ----
NS = len(S)
ent_rows = np.flatnonzero(deliv)
ek = np.sort(A["p_real"][ent_rows] * 1e7 + A["h_ent"][ent_rows])
pk = np.sort(A["p_real"][hasp] * 1e7 + A["h_pick"][hasp])
base = Sp * 1e7 - 1e6
npre = (
    np.searchsorted(ek, Sp * 1e7 + Sh_ll, "left") - np.searchsorted(ek, base, "left")
) - (np.searchsorted(pk, Sp * 1e7 + Sh_ll, "left") - np.searchsorted(pk, base, "left"))
npre = np.maximum(npre, 0)
bc = lambda m, key: np.bincount(key[m], minlength=NS)
n_ped = np.bincount(sid, minlength=NS)
v_fus_out = bc(A["fus"], sid)
v_fus_in = bc(A["fus"], np.maximum(ent, 0))
v_rec = np.bincount(A["pick_sid"][hasp], minlength=NS)
b2_ped = bc(r_ent, sid)
ine_fus = bc(r_ine, np.maximum(ent, 0))
rec_l = bc(r_rec, np.maximum(A["pick_sid"], 0))
vis = Sest != 2
ghost = np.where(vis, rng.poisson(P["lam_fantasma"], NS), 0)
b1 = np.where(vis, rng.binomial(npre, pl), 0)
conf = vis & (n_ped > 0) & (b2_ped == n_ped)
inc_ent = vis & (n_ped > 0) & ~conf
LP = pd.DataFrame(
    dict(
        id_parada=S.stop_id.values,
        ts_llegada=ts(Sh_ll),
        ts_salida=ts(Sh_sa),
        n_pedido=n_ped,
        n_b1_leidas=b1,
        n_b2_pedido_leidas=np.where(vis, b2_ped, 0),
        n_inesperadas=np.where(vis, ine_fus + ghost, 0),
        n_recogidas_leidas=np.where(vis, rec_l, 0),
        entrega_confirmada=conf,
        incidencia_entrega=inc_ent,
        v_presentes_antes=np.where(vis, npre, 0),
        v_recogidas=np.where(vis, v_rec, 0),
        v_fusion_salida=v_fus_out,
        v_fusion_entrada=np.where(vis, v_fus_in, 0),
        v_fantasma=ghost,
    )
)
LP = LP[vis & (n_ped > 0)].reset_index(drop=True)

# confirmacion por voz: el repartidor declara cuantas cubetas deja (a veces se equivoca o no confirma)
vs = np.flatnonzero(vis & (n_ped > 0))
vs = vs[rng.random(len(vs)) >= P["p_sin_voz"]]
esp_v = n_ped[vs]
err_v = rng.random(len(vs)) < P["p_error_voz"]
decl_v = np.where(
    err_v, np.maximum(0, esp_v + rng.choice([-2, -1, 1, 2], len(vs))), esp_v
)
VZ = pd.DataFrame(
    dict(
        id_parada=S.stop_id.values[vs],
        ts=ts(Sh_sa[vs] + rng.uniform(0, 0.02, len(vs))),
        n_declaradas=decl_v,
        n_esperadas=esp_v,
        coincide=decl_v == esp_v,
    )
)

# ---- paradas, asignaciones, inventario, metricas ----
est_txt = np.array(["entregada", "fusionada", "no_visitada"])
PD = pd.DataFrame(
    dict(
        id_parada=S.stop_id.values,
        dia_sim=S.dia.values,
        fecha=day0 + pd.to_timedelta(S.dia.values - 1, unit="D"),
        id_transporte=Strans,
        orden=S.orden_normalizado.values,
        cod_farmacia=S.cod_farmacia.values,
        cubetas_previstas=S.n.values,
        cubetas_asignadas=n_ped,
        estado=est_txt[Sest],
        ts_llegada=ts(Sh_ll),
        ts_salida=ts(Sh_sa),
        ts_fin_transporte=ts(S.h_fin.values),
        farmacia_grande=res["grande_p"][Sp],
        origen_horas=np.where(S.dia.values == DR, S.origen_t.values, "simulado"),
    )
)
est_c = Sest[sid]
farm_arr = np.array(farm, dtype=object)
AS = pd.DataFrame(
    dict(
        dia_carga=A["dia"],
        fecha=day0 + pd.to_timedelta(A["dia"] - 1, unit="D"),
        cubeta_id=A["cubeta_id"],
        id_parada=sid,
        id_transporte=Strans[sid],
        orden=S.orden_normalizado.values[sid],
        cod_farmacia_pedido=S.cod_farmacia.values[sid],
        cod_farmacia_real=np.where(deliv, farm_arr[np.maximum(A["p_real"], 0)], None),
        estado_parada=est_txt[est_c],
        cubeta_fusionada=A["fus"],
        retencion_rapida=A["rap"],
        ts_salida=ts(Sh_ini[sid]),
        ts_entrega=ts(A["h_ent"]),
        ts_recogida=ts(A["h_pick"]),
        ts_retorno_almacen=ts(np.where(retok, A["h_ret"], np.nan)),
        ts_fin_lavado=ts(np.where(retok, A["h_ready"], np.nan)),
        retencion_dias=np.round(A["ret_h"] / 24, 3),
        ciclo_dias=np.round(
            np.where(retok, (A["h_ret"] - Sh_ini[sid]) / 24, np.nan), 3
        ),
        es_arranque=A["dia"] <= P["arranque"],
    )
)
AS.loc[AS.ts_entrega.isna(), "ts_recogida"] = pd.NaT
t12 = (np.arange(1, P["dias"] + 1) - 1) * 24.0 + 12.0
pp_ = np.arange(len(farm))
inv = np.zeros((P["dias"], len(farm)), int)
for i, t in enumerate(t12):
    ce = np.searchsorted(ek, pp_ * 1e7 + t, "right") - np.searchsorted(
        ek, pp_ * 1e7 - 1e6, "left"
    )
    cp = np.searchsorted(pk, pp_ * 1e7 + t, "right") - np.searchsorted(
        pk, pp_ * 1e7 - 1e6, "left"
    )
    inv[i] = ce - cp
INV = pd.DataFrame(
    dict(
        dia_sim=np.repeat(np.arange(1, P["dias"] + 1), len(farm)),
        cod_farmacia=np.tile(farm, P["dias"]),
        cubetas_en_farmacia_12h=inv.ravel(),
    )
)
INV["fecha"] = day0 + pd.to_timedelta(INV.dia_sim - 1, unit="D")
INV = INV[["dia_sim", "fecha", "cod_farmacia", "cubetas_en_farmacia_12h"]]
MET = M.copy()
MET["fecha"] = day0 + pd.to_timedelta(MET.dia_sim - 1, unit="D")
MET["es_arranque"] = MET.dia_sim <= P["arranque"]
MET = MET[
    [
        "dia_sim",
        "fecha",
        "es_arranque",
        "tipo_dia",
        "factor_volumen",
        "pedidas",
        "asignadas",
        "faltante",
        "disponibles_inicio",
        "fuera_12h",
        "en_farmacia_12h",
        "en_furgoneta_12h",
    ]
]
dd = lambda d: day0 + pd.Timedelta(days=d - 1)
INCT = pd.DataFrame(
    [(t, d0, d1, dd(d0), dd(d1), a, det) for t, d0, d1, a, det in res["INC"]],
    columns=[
        "tipo",
        "dia_sim_inicio",
        "dia_sim_fin",
        "fecha_inicio",
        "fecha_fin",
        "afectado",
        "descripcion",
    ],
)
INCT["origen"] = "simulado (verdad para evaluar el detector)"

# ---- tablas de referencia ----
fa = pd.read_csv(args.farmacias, dtype={"cod_farmacia": str})
volday = tf.groupby("cod_farmacia").cubetas_previstas.sum()
FA = (
    pd.DataFrame(
        dict(
            cod_farmacia=fa.cod_farmacia,
            zona=fa.zona,
            latitud_aprox=fa.latitud_aprox,
            longitud_aprox=fa.longitud_aprox,
            farmacia_grande=fa.cod_farmacia.isin(big),
            cubetas_dia_real=fa.cod_farmacia.map(volday).values,
            origen="real (anonimizado)",
        )
    )
    .sort_values("cod_farmacia")
    .reset_index(drop=True)
)
TT = tr.copy()
TT["ts_inicio"] = BASE_REAL + pd.to_timedelta(TT.h_ini, unit="h")
TT["ts_fin"] = BASE_REAL + pd.to_timedelta(TT.h_fin, unit="h")
TT = (
    TT[["id_transporte", "reparto", "ts_inicio", "ts_fin"]]
    .sort_values("id_transporte")
    .reset_index(drop=True)
)
TT["origen"] = "real (anonimizado)"
CU = pd.DataFrame(dict(cubeta_id=np.arange(1, P["flota"] + 1), origen="simulado"))
PARM = pd.DataFrame(
    [
        (k, json.dumps(v) if isinstance(v, (tuple, list, dict)) else str(v))
        for k, v in P.items()
    ],
    columns=["parametro", "valor"],
)
PARE = pd.DataFrame(par_rows, columns=["escenario", "parametro", "valor"])

con = duckdb.connect(DB)
for k, df in [
    ("farmacia", FA),
    ("transporte", TT),
    ("cubeta", CU),
    ("parada_dia", PD),
    ("asignacion_cubeta", AS),
    ("evento_cubeta", EV),
    ("lectura_pda_parada", LP),
    ("confirmacion_voz", VZ),
    ("inventario_farmacia_dia", INV),
    ("metricas_dia", MET),
    ("incidencia_inyectada", INCT),
    ("escenarios", ESCN),
    ("escenarios_resumen", ESCR),
    ("parametros_simulacion", PARM),
    ("parametros_escenarios", PARE),
]:
    con.register("d", df)
    con.execute(f"create table {k} as select * from d")
    con.unregister("d")
con.execute("""create view v_retencion_observada as
  select e.cubeta_id, e.dia_carga, e.id_parada as id_parada_entrega, e.ts as ts_entregada, r.ts as ts_recogida,
         round(epoch(r.ts - e.ts)/86400.0, 2) as retencion_dias_observada
  from evento_cubeta e join evento_cubeta r on r.cubeta_id=e.cubeta_id and r.dia_carga=e.dia_carga and r.tipo_evento='recogida'
  where e.tipo_evento='entregada' """)

# ---- diccionario y consultas de ejemplo dentro de la propia base ----
T = {
    "farmacia": (
        "Farmacias que reciben cubetas. Codigo anonimizado, coordenadas redondeadas (~1 km).",
        "real (anonimizado)",
        "Mapa, filtros por zona, saber cuales son grandes",
        {
            "cod_farmacia": "Alias F0001... (no es el codigo real de COFAS)",
            "zona": "Municipio o zona",
            "latitud_aprox": "Latitud redondeada a 2 decimales",
            "longitud_aprox": "Longitud redondeada a 2 decimales",
            "farmacia_grande": "5 % de farmacias con mas cubetas el dia real",
            "cubetas_dia_real": "Cubetas previstas para esa farmacia el 24-nov-2026",
        },
    ),
    "transporte": (
        "Transportes (furgonetas) del dia real. Se repiten cada dia simulado con pequenas variaciones.",
        "real (anonimizado)",
        "Saber que reparto es cada transporte",
        {
            "id_transporte": "Alias T001...",
            "reparto": "Tipo de reparto",
            "ts_inicio": "Salida real el 24-nov-2026",
            "ts_fin": "Fin real el 24-nov-2026",
            "origen": "",
        },
    ),
    "cubeta": (
        "Flota simulada de cubetas.",
        "simulado",
        "Contar cubetas; el tamano de la flota es un supuesto",
        {
            "cubeta_id": "Identificador de cubeta (equivale a la etiqueta RFID)",
            "origen": "",
        },
    ),
    "parada_dia": (
        "Una fila por parada y dia: que se esperaba entregar y cuando llego el vehiculo.",
        "simulado (el 24-nov-2026 usa horas reales o derivadas del GPS)",
        "Reparto del dia, retrasos, paradas no visitadas",
        {
            "id_parada": "Clave de la parada (une con eventos, asignaciones y lecturas)",
            "dia_sim": "Dia de simulacion (91 = 24-nov-2026)",
            "fecha": "",
            "id_transporte": "",
            "orden": "Orden de la parada en la ruta",
            "cod_farmacia": "",
            "cubetas_previstas": "Cubetas pedidas",
            "cubetas_asignadas": "Cubetas realmente cargadas (menos que las previstas si faltaron cubetas)",
            "estado": "entregada / fusionada (se mezcla una cubeta con la parada siguiente) / no_visitada",
            "ts_llegada": "",
            "ts_salida": "",
            "ts_fin_transporte": "Hora a la que el transporte vuelve al almacen",
            "farmacia_grande": "",
            "origen_horas": "real, derivado (GPS) o simulado",
        },
    ),
    "asignacion_cubeta": (
        "VERDAD de la simulacion: el recorrido completo de cada cubeta en cada carga. No es lo que veria el sistema.",
        "simulado",
        "Evaluar el agente y los modelos, nunca como fuente de la demo",
        {
            "dia_carga": "Dia en que sale del almacen",
            "fecha": "",
            "cubeta_id": "",
            "id_parada": "Parada a la que iba destinada",
            "id_transporte": "",
            "orden": "",
            "cod_farmacia_pedido": "Farmacia del pedido",
            "cod_farmacia_real": "Farmacia donde acaba de verdad (distinta si hubo fusion; vacio si no se visito)",
            "estado_parada": "",
            "cubeta_fusionada": "True si se dejo en otra farmacia por mezcla",
            "retencion_rapida": "True si la farmacia la devuelve en pocas horas",
            "ts_salida": "Salida del muelle",
            "ts_entrega": "Entrega en la farmacia",
            "ts_recogida": "Recogida en la farmacia",
            "ts_retorno_almacen": "Llegada al almacen (vacio si aun no ha vuelto al terminar la simulacion)",
            "ts_fin_lavado": "Disponible de nuevo",
            "retencion_dias": "Dias en la farmacia (entrega a recogida)",
            "ciclo_dias": "Salida del muelle a vuelta al almacen",
            "es_arranque": "True en los primeros 90 dias (calentamiento, no analizar)",
        },
    ),
    "evento_cubeta": (
        "Lo que el sistema OBSERVA: lecturas ya filtradas, con fallos de lectura incluidos. Es la tabla base de la demo.",
        "simulado",
        "Trazabilidad por cubeta, tiempos entre puntos, cubetas sin lectura",
        {
            "ts": "Momento del evento",
            "cubeta_id": "",
            "tipo_evento": "salida_muelle / entregada / recogida / retorno_almacen / lavado_entrada / lavado_salida / lectura_inesperada",
            "lector": "portal_muelle, pda, furgoneta, portal_retorno, tunel_entrada, tunel_salida",
            "id_parada": "Parada relacionada (en retorno y lavado, la de la recogida)",
            "id_transporte": "",
            "dia_carga": "Dia de salida de esa carga (junto a cubeta_id identifica el viaje)",
            "origen": "",
        },
    ),
    "lectura_pda_parada": (
        "Resumen de los dos barridos de la PDA en cada parada visitada. Las columnas v_ son la verdad de la simulacion, solo para evaluar.",
        "simulado",
        "Confirmar entregas, medir retencion en farmacia, detectar fusiones",
        {
            "id_parada": "",
            "ts_llegada": "",
            "ts_salida": "",
            "n_pedido": "Cubetas esperadas",
            "n_b1_leidas": "Cubetas detectadas en el barrido 1 (antes de entregar), es decir las que ya estaban",
            "n_b2_pedido_leidas": "Cubetas del pedido leidas en el barrido 2",
            "n_inesperadas": "Cubetas leidas que no son del pedido (fusion o lectura fantasma)",
            "n_recogidas_leidas": "Cubetas recogidas y leidas en la furgoneta",
            "entrega_confirmada": "True si todas las del pedido salen en el barrido 2",
            "incidencia_entrega": "True si falta alguna",
            "v_presentes_antes": "VERDAD: cubetas que habia",
            "v_recogidas": "VERDAD: cubetas recogidas",
            "v_fusion_salida": "VERDAD: cubetas del pedido dejadas en otra farmacia",
            "v_fusion_entrada": "VERDAD: cubetas ajenas dejadas aqui por fusion",
            "v_fantasma": "VERDAD: lecturas fantasma",
        },
    ),
    "confirmacion_voz": (
        "Lo que el repartidor declara por voz al terminar cada parada frente a lo esperado. Hay paradas sin confirmacion.",
        "simulado",
        "Desajustes de voz, comparar con la lectura de la PDA",
        {
            "id_parada": "",
            "ts": "",
            "n_declaradas": "Cubetas que dice haber dejado",
            "n_esperadas": "Cubetas del pedido",
            "coincide": "True si lo declarado coincide con el pedido",
        },
    ),
    "inventario_farmacia_dia": (
        "Cubetas que hay en cada farmacia a las 12:00 de cada dia.",
        "simulado (verdad)",
        "Mapa de retencion, ranking de farmacias",
        {"dia_sim": "", "fecha": "", "cod_farmacia": "", "cubetas_en_farmacia_12h": ""},
    ),
    "metricas_dia": (
        "Fotografia diaria de la flota y tipo de dia.",
        "simulado",
        "Cuadro de mando de flota, previsiones",
        {
            "dia_sim": "",
            "fecha": "",
            "es_arranque": "",
            "tipo_dia": "real / flojo / normal / alto / pico / pico_extraordinario (incidencia inyectada)",
            "factor_volumen": "Multiplicador de volumen respecto al dia real",
            "pedidas": "Cubetas pedidas ese dia",
            "asignadas": "Cubetas realmente cargadas",
            "faltante": "Pedidas menos asignadas (falta de flota)",
            "disponibles_inicio": "Cubetas listas en el almacen al empezar el dia",
            "fuera_12h": "Cubetas fuera del almacen a las 12:00",
            "en_farmacia_12h": "De ellas, en farmacias",
            "en_furgoneta_12h": "De ellas, en furgonetas",
        },
    ),
    "incidencia_inyectada": (
        "Incidencias que se meten a proposito para comprobar que el agente las detecta.",
        "simulado (verdad)",
        "Evaluar la deteccion",
        {
            "tipo": "",
            "dia_sim_inicio": "",
            "dia_sim_fin": "",
            "fecha_inicio": "",
            "fecha_fin": "",
            "afectado": "Farmacia o transporte afectado",
            "descripcion": "",
            "origen": "",
        },
    ),
    "escenarios": (
        "Serie diaria de flota en tres escenarios (sin incidencias inyectadas). Los tres tienen los mismos dias de volumen.",
        "simulado",
        "Comparar optimista, base y pesimista",
        {
            "dia_sim": "",
            "fecha": "",
            "escenario": "",
            "tipo_dia": "",
            "factor_volumen": "",
            "pedidas": "",
            "asignadas": "",
            "faltante": "",
            "disponibles_inicio": "",
            "fuera_12h": "",
            "en_farmacia_12h": "",
            "en_furgoneta_12h": "",
        },
    ),
    "escenarios_resumen": (
        "Una fila por escenario con ciclo medio y faltantes.",
        "simulado",
        "Resumen de escenarios",
        {
            "escenario": "",
            "ciclo_medio_d": "Dias medios de salida a vuelta",
            "ciclo_p50_d": "",
            "ciclo_p95_d": "",
            "cubetas_faltantes": "Cubetas que no se pudieron cargar por falta de flota",
            "dias_con_falta": "",
            "disponibles_medio": "",
            "fuera_12h_medio": "",
        },
    ),
    "parametros_simulacion": (
        "Parametros de la corrida base.",
        "simulado",
        "Reproducir la simulacion",
        {"parametro": "", "valor": ""},
    ),
    "parametros_escenarios": (
        "Parametros que cambian entre escenarios.",
        "simulado",
        "Reproducir los escenarios",
        {"escenario": "", "parametro": "", "valor": ""},
    ),
    "v_retencion_observada": (
        "Vista: retencion calculada solo con eventos observados (entregada y recogida de la misma carga).",
        "simulado",
        "Retencion por farmacia sin usar la verdad",
        {
            "cubeta_id": "",
            "dia_carga": "",
            "id_parada_entrega": "",
            "ts_entregada": "",
            "ts_recogida": "",
            "retencion_dias_observada": "",
        },
    ),
}
rows_c = []
for k, v in T.items():
    for cn, ct in (
        con.execute(f"describe {k}")
        .df()[["column_name", "column_type"]]
        .values.tolist()
    ):
        rows_c.append((k, cn, ct, v[3].get(cn, "")))
con.register(
    "a",
    pd.DataFrame(
        [(k, v[0], v[1], v[2]) for k, v in T.items()],
        columns=["tabla", "contenido", "origen", "para_que_sirve"],
    ),
)
con.execute("create table diccionario_tablas as select * from a")
con.unregister("a")
con.register(
    "a", pd.DataFrame(rows_c, columns=["tabla", "columna", "tipo", "descripcion"])
)
con.execute("create table diccionario_columnas as select * from a")
con.unregister("a")
fmax = day0 + pd.Timedelta(days=P["dias"] - 1)
Q = [
    (
        "Que farmacias retienen mas cubetas un dia concreto (12:00)?",
        "select i.cod_farmacia, f.zona, i.cubetas_en_farmacia_12h from inventario_farmacia_dia i join farmacia f using(cod_farmacia) where i.fecha='2026-12-07' order by 3 desc limit 10",
    ),
    (
        "Retencion media observada por farmacia (ultimos 30 dias)",
        "select p.cod_farmacia, count(*) cubetas, round(avg(r.retencion_dias_observada),1) dias_medios from v_retencion_observada r join parada_dia p on p.id_parada=r.id_parada_entrega where p.fecha>='2027-01-20' group by 1 having count(*)>=30 order by 3 desc limit 10",
    ),
    (
        "Entregas con incidencia en un dia",
        "select p.cod_farmacia, p.id_transporte, l.n_pedido, l.n_b2_pedido_leidas, l.n_inesperadas from lectura_pda_parada l join parada_dia p using(id_parada) where p.fecha='2026-12-08' and l.incidencia_entrega order by l.n_inesperadas desc limit 10",
    ),
    (
        "Cubetas devueltas al almacen sin lectura en el portal de retorno (hay que revisarlas)",
        "select a.cubeta_id, a.ts_retorno_almacen from asignacion_cubeta a left join evento_cubeta e on e.cubeta_id=a.cubeta_id and e.dia_carga=a.dia_carga and e.tipo_evento='retorno_almacen' where a.ts_retorno_almacen::date='2027-01-12' and e.cubeta_id is null limit 10",
    ),
    (
        "Dias con menos cubetas listas o con falta de flota",
        "select fecha, tipo_dia, pedidas, disponibles_inicio, faltante from metricas_dia where not es_arranque order by disponibles_inicio limit 10",
    ),
    (
        "Volumen medio por tipo de dia",
        "select tipo_dia, count(*) dias, round(avg(pedidas)) pedidas_medias from metricas_dia where not es_arranque group by 1 order by 3",
    ),
    ("Comparar escenarios", "select * from escenarios_resumen"),
]
con.register("a", pd.DataFrame(Q, columns=["pregunta", "sql"]))
con.execute("create table consultas_ejemplo as select * from a")
con.unregister("a")
for p, s in Q:
    con.execute(s).df()
con.execute("checkpoint")
con.close()
print(
    f"Listo: {DB} ({os.path.getsize(DB)/1e6:.0f} MB) | {len(AS):,} asignaciones, {len(EV):,} eventos, {len(PD):,} paradas, {len(LP):,} lecturas PDA"
)
