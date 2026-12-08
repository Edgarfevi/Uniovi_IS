"""Simulacion del flujo de cubetas COFAS (gemelo de procesos).

Parte de UN dia real (24-nov-2026, ver patron_dia_real.csv, ya anonimizado) y genera 180 dias:
cada dia es el patron real escalado segun el tipo de dia (flojo / normal / alto / pico) y el dia de la semana.
No necesita los datos reales de COFAS. Se usa desde generar_datos.py.
"""

import pandas as pd, numpy as np, os

BASE_REAL = pd.Timestamp("2026-11-24")  # martes, el dia real

P0 = dict(
    flota=30000,
    dias=180,
    arranque=90,
    semilla=20261124,
    # --- volumen diario ---
    tipos_dia={
        "flojo": (0.10, 0.65),
        "normal": (0.65, 1.00),
        "alto": (0.17, 1.25),
        "pico": (0.08, 1.50),
    },  # nombre: (probabilidad, factor de volumen)
    factor_semana=(
        1.10,
        1.05,
        1.00,
        1.00,
        1.10,
        0.85,
        0.60,
    ),  # lunes..domingo (supuesto, no medido). El martes real queda en 1.
    ruido_dia=0.04,
    jitter_vol=0.15,
    jitter_min=20,
    # --- retencion en farmacia ---
    p_rapida=0.15,
    rapida_h=(1.5, 8.0),
    cuerpo_media_d=3.0,
    cuerpo_forma=2.0,
    mult_grande=4.0,
    cuerpo_max_d=30.0,
    p_cola=0.03,
    mult_cola_grande=2.0,
    cola_mediana_d=30.0,
    cola_sigma=0.6,
    cola_max_d=150.0,
    hoard_sigma=0.5,
    # --- fallos del proceso ---
    p_fusion=0.06,
    p_no_visita=None,
    lavado_h=(1.0, 4.0),
    # --- lecturas RFID ---
    p_lect_fijo=0.98,
    p_lect_barrido=0.97,
    p_lect_furgo=0.97,
    lam_fantasma=0.10,
    # --- confirmacion por voz del repartidor ---
    p_error_voz=0.05,
    p_sin_voz=0.05,
)

ESC = {
    "optimista": dict(
        cuerpo_media_d=2.0,
        p_cola=0.015,
        p_fusion=0.024,
        p_lect_fijo=0.99,
        p_lect_barrido=0.99,
        p_lect_furgo=0.99,
        lam_fantasma=0.05,
    ),
    "base": dict(),
    "pesimista": dict(
        cuerpo_media_d=4.5,
        p_cola=0.06,
        p_fusion=0.097,
        p_lect_fijo=0.95,
        p_lect_barrido=0.93,
        p_lect_furgo=0.93,
        lam_fantasma=0.20,
    ),
}


def load_patron(path):
    """Lee el patron del dia real (paradas con horas en horas desde las 00:00 del 24-nov-2026)."""
    tf = pd.read_csv(
        path, dtype={"id_transporte": str, "cod_farmacia": str, "reparto": str}
    )
    tf = tf.sort_values(["id_transporte", "orden_normalizado"]).reset_index(drop=True)
    tf["visita_gps"] = tf.visita_gps.astype(bool)
    vol = (
        tf.groupby("cod_farmacia").cubetas_previstas.sum().sort_values(ascending=False)
    )
    big = set(tf.cod_farmacia[tf.grande.astype(bool)])
    farm = sorted(tf.cod_farmacia.unique())
    pidx = {c: i for i, c in enumerate(farm)}
    tf["p"] = tf.cod_farmacia.map(pidx)
    tr = (
        tf.groupby("id_transporte")
        .agg(
            reparto=("reparto", "first"),
            h_ini=("h_ini", "first"),
            h_fin=("h_fin", "first"),
        )
        .reset_index()
    )
    p_nv = float(1 - tf.visita_gps.mean())
    return tf, tr, farm, pidx, big, vol, p_nv


def simulate(P, R, inc_on=False, full=False):
    tf, tr, farm, pidx, big, vol, p_nv = R
    P = dict(P)
    if P["p_no_visita"] is None:
        P["p_no_visita"] = round(p_nv, 4)
    rng = np.random.default_rng(P["semilla"])
    D = P["dias"]
    DR = P["arranque"] + 1
    NP = len(farm)
    BASE_SIM = BASE_REAL - pd.Timedelta(days=P["arranque"])
    grande_p = np.array([c in big for c in farm])
    hf = np.exp(rng.normal(0, P["hoard_sigma"], NP)) / np.exp(P["hoard_sigma"] ** 2 / 2)
    trs = np.array(sorted(tr.id_transporte.unique()))
    tnames = list(P["tipos_dia"].keys())
    tprob = np.array([P["tipos_dia"][k][0] for k in tnames])
    tprob = tprob / tprob.sum()
    tfac = {k: P["tipos_dia"][k][1] for k in tnames}
    fsem = P["factor_semana"]
    ref_wd = BASE_REAL.weekday()

    # ---- incidencias inyectadas (verdad para evaluar el detector) ----
    INC = []
    volfac = {}
    fus_tr = {}
    ruta_caida = {}
    lav_dia = {}
    acap = None
    fallo = None
    if inc_on:
        trvol = (
            tf.groupby("id_transporte")
            .cubetas_previstas.sum()
            .sort_values(ascending=False)
        )
        d = DR + 14
        volfac[d] = 1.7
        INC.append(
            (
                "pico_extraordinario",
                d,
                d,
                None,
                "Volumen del dia 70 % por encima de lo normal (mas que un dia pico habitual)",
            )
        )
        d = DR + 27
        ruta_caida[d] = trvol.index[0]
        INC.append(
            (
                "ruta_caida",
                d,
                d,
                trvol.index[0],
                "Un transporte completo no visita ninguna farmacia (sus cubetas vuelven sin entregar)",
            )
        )
        d = DR + 41
        fus_tr[d] = trvol.index[1]
        INC.append(
            (
                "fusion_masiva",
                d,
                d,
                trvol.index[1],
                "Un transporte mezcla cubetas en el 45 % de sus paradas",
            )
        )
        d = DR + 49
        fallo = (d, 8.0, 12.0)
        INC.append(
            (
                "fallo_lector_retorno",
                d,
                d,
                None,
                "El portal de retorno no registra lecturas entre las 08:00 y las 12:00",
            )
        )
        d = DR + 59
        lav_dia[d] = 3.0
        INC.append(
            (
                "lavado_lento",
                d,
                d,
                None,
                "El lavado tarda el triple en las cubetas que llegan ese dia (se ve en el tiempo entre lavado_entrada y lavado_salida)",
            )
        )
        acap = (pidx[vol.index[150]], DR + 30, DR + 44)
        INC.append(
            (
                "farmacia_acaparadora",
                DR + 30,
                DR + 44,
                vol.index[150],
                "Una farmacia retiene sus cubetas mucho mas tiempo de lo normal",
            )
        )

    # ---- paradas de todos los dias (se generan antes para poder calcular recogidas) ----
    rows = []
    DAYS = []
    for d in range(1, D + 1):
        s = tf.copy()
        off = (d - 1) * 24.0
        wd = (BASE_SIM + pd.Timedelta(days=d - 1)).weekday()
        if d == DR:
            tipo = "real"
            fac = 1.0
            s["n"] = s.cubetas_previstas
            sh = np.zeros(len(s))
            nv = ~s.visita_gps.values
            s["origen_t"] = s.origen_t.values
        else:
            tipo = str(rng.choice(tnames, p=tprob))
            fac = (
                tfac[tipo]
                * fsem[wd]
                / fsem[ref_wd]
                * rng.uniform(1 - P["ruido_dia"], 1 + P["ruido_dia"])
            )
            if d in volfac:
                fac *= volfac[d]
                tipo = "pico_extraordinario"
            s["n"] = np.maximum(
                0,
                np.rint(
                    s.cubetas_previstas
                    * fac
                    * rng.lognormal(0, P["jitter_vol"], len(s))
                ),
            ).astype(int)
            shift = pd.Series(rng.normal(0, P["jitter_min"] / 60, len(trs)), index=trs)
            sh = s.id_transporte.map(shift).values
            nv = rng.random(len(s)) < P["p_no_visita"]
            s["origen_t"] = "simulado"
            if d in ruta_caida:
                nv = nv | (s.id_transporte.values == ruta_caida[d])
        DAYS.append(dict(dia_sim=d, tipo_dia=tipo, factor_volumen=round(fac, 3)))
        for c in ["h_ini", "h_fin", "h_lleg", "h_sal"]:
            s[c] = s[c] + off + sh
        s["nv"] = nv
        s["dia"] = d
        s = s[s.n > 0].reset_index(drop=True)
        same_next = np.r_[
            s.id_transporte.values[1:] == s.id_transporte.values[:-1], False
        ]
        nv_next = np.r_[s.nv.values[1:], True]
        s["elegible_fusion"] = same_next & ~nv_next & ~s.nv.values
        pf = np.where(
            s.id_transporte.values == fus_tr.get(d, "__"), 0.45, P["p_fusion"]
        )
        fu = s.elegible_fusion.values & (rng.random(len(s)) < pf)
        s["cod_estado"] = np.where(s.nv, 2, np.where(fu, 1, 0))
        rows.append(s)
    DAYS = pd.DataFrame(DAYS)
    S = pd.concat(rows, ignore_index=True)
    S["stop_id"] = np.arange(len(S))
    sameT = np.r_[
        (S.id_transporte.values[1:] == S.id_transporte.values[:-1])
        & (S.dia.values[1:] == S.dia.values[:-1]),
        False,
    ]
    S["next_sid"] = np.where(sameT, S.stop_id.values + 1, -1)
    Sp = S.p.values
    Sest = S.cod_estado.values
    Sh_ini = S.h_ini.values
    Sh_fin = S.h_fin.values
    Sh_ll = S.h_lleg.values
    Sh_sa = S.h_sal.values
    Snext = S.next_sid.values
    Sh_ent = Sh_ll + 0.5 * (Sh_sa - Sh_ll)
    Sh_pick = Sh_ll + 0.4 * (Sh_sa - Sh_ll)
    vis = Sest != 2
    VK = Sp[vis] * 1e7 + Sh_ll[vis]
    o = np.argsort(VK, kind="stable")
    VK = VK[o]
    Vp = Sp[vis][o]
    Vsid = S.stop_id.values[vis][o]
    dia_ix = {d: np.flatnonzero(S.dia.values == d) for d in range(1, D + 1)}

    # ---- bucle de flota ----
    N = P["flota"]
    ids = np.arange(1, N + 1)
    ready = np.full(N, -1e9)
    A = {
        k: []
        for k in [
            "dia",
            "cubeta_id",
            "sid",
            "ent_sid",
            "fus",
            "rap",
            "h_ent",
            "h_pick",
            "pick_sid",
            "h_ret",
            "h_ready",
            "p_real",
            "ret_h",
        ]
    }
    M = []
    for d in range(1, D + 1):
        off = (d - 1) * 24.0
        ix = dia_ix[d]
        need = int(S.n.values[ix].sum())
        avail = np.flatnonzero(ready <= off)
        falt = max(0, need - len(avail))
        take = rng.choice(avail, size=min(need, len(avail)), replace=False)
        keep = np.ones(need, bool)
        if falt > 0:
            keep = np.zeros(need, bool)
            keep[rng.choice(need, size=len(take), replace=False)] = True
        sid = np.repeat(ix, S.n.values[ix])[keep]
        ci = take[rng.permutation(len(take))]
        n = len(sid)
        cub = ids[ci]
        est = Sest[sid]
        fus = np.zeros(n, bool)
        fs = np.flatnonzero(est == 1)
        if len(fs):
            _, first = np.unique(sid[fs], return_index=True)
            fus[fs[first]] = True
        ent_sid = np.where(fus, Snext[sid], sid)
        ent_sid = np.where(est == 2, -1, ent_sid)
        deliv = est != 2
        p_real = np.where(deliv, Sp[np.maximum(ent_sid, 0)], -1)
        h_ent = np.where(deliv, Sh_ent[np.maximum(ent_sid, 0)], np.nan)
        # retencion en la farmacia: mezcla de devolucion rapida, cuerpo (gamma) y cola larga
        pr = np.maximum(p_real, 0)
        gr = grande_p[pr]
        hfp = hf[pr]
        mult = np.where(gr, P["mult_grande"], 1.0)
        if acap is not None and acap[1] <= d <= acap[2]:
            mult = np.where(p_real == acap[0], 6.0, mult)
        body = np.minimum(
            rng.gamma(
                P["cuerpo_forma"], P["cuerpo_media_d"] * hfp * mult / P["cuerpo_forma"]
            ),
            P["cuerpo_max_d"],
        )
        pc = np.minimum(
            0.5, P["p_cola"] * np.where(gr, P["mult_cola_grande"], 1.0) * hfp
        )
        if acap is not None and acap[1] <= d <= acap[2]:
            pc = np.where(p_real == acap[0], 0.5, pc)
        tail = np.minimum(
            rng.lognormal(np.log(P["cola_mediana_d"]), P["cola_sigma"], n),
            P["cola_max_d"],
        )
        ret_d = np.where(rng.random(n) < pc, tail, body)
        rap = deliv & (rng.random(n) < P["p_rapida"])
        ret_h = np.where(rap, rng.uniform(*P["rapida_h"], n), ret_d * 24.0)
        rel = h_ent + ret_h
        # recogida: primera parada visitada de esa farmacia despues de liberar la cubeta
        idx = np.searchsorted(
            VK,
            np.where(deliv, p_real, 0) * 1e7 + np.where(deliv, rel, 0.0),
            side="left",
        )
        idc = np.minimum(idx, len(VK) - 1)
        okp = deliv & (idx < len(VK)) & (Vp[idc] == p_real)
        pick_sid = np.where(okp, Vsid[idc], -1)
        psx = np.maximum(pick_sid, 0)
        h_pick = np.where(okp, Sh_pick[psx], np.nan)
        h_ret = np.where(okp, Sh_fin[psx] + rng.uniform(0.1, 0.4, n), 1e9)
        nvr = est == 2
        h_ret = np.where(nvr, Sh_fin[sid] + rng.uniform(0.1, 0.4, n), h_ret)
        lav = rng.uniform(*P["lavado_h"], n)
        for dl, mu in lav_dia.items():
            lav = np.where(
                (h_ret >= (dl - 1) * 24.0) & (h_ret < dl * 24.0), lav * mu, lav
            )
        hr = np.where(h_ret >= 1e8, 1e9, h_ret)
        ready[ci] = hr + lav
        for k, v in [
            ("dia", np.full(n, d)),
            ("cubeta_id", cub),
            ("sid", sid),
            ("ent_sid", ent_sid),
            ("fus", fus),
            ("rap", rap),
            ("h_ent", h_ent),
            ("h_pick", h_pick),
            ("pick_sid", pick_sid),
            ("h_ret", h_ret),
            ("h_ready", np.where(h_ret >= 1e8, 1e9, h_ret + lav)),
            ("p_real", p_real),
            ("ret_h", np.where(deliv, ret_h, np.nan)),
        ]:
            A[k].append(v)
        M.append(
            dict(
                dia_sim=d,
                pedidas=need,
                asignadas=int(n),
                faltante=falt,
                disponibles_inicio=int(len(avail)),
            )
        )
    A = {k: np.concatenate(v) for k, v in A.items()}
    M = pd.DataFrame(M).merge(DAYS, on="dia_sim")
    # cubetas fuera del almacen a las 12:00
    sid = A["sid"]
    h_sal_t = Sh_ini[sid]
    t12 = (M.dia_sim.values - 1) * 24.0 + 12.0
    ss = np.sort(h_sal_t)
    rr = np.sort(A["h_ret"])
    M["fuera_12h"] = np.searchsorted(ss, t12, side="right") - np.searchsorted(
        rr, t12, side="right"
    )
    dv = ~np.isnan(A["h_ent"])
    ee = np.sort(A["h_ent"][dv])
    pp = np.sort(A["h_pick"][~np.isnan(A["h_pick"])])
    M["en_farmacia_12h"] = np.searchsorted(ee, t12, side="right") - np.searchsorted(
        pp, t12, side="right"
    )
    M["en_furgoneta_12h"] = M.fuera_12h - M.en_farmacia_12h
    ciclo = (A["h_ret"] - h_sal_t) / 24.0
    okc = (A["h_ret"] < 1e8) & (A["dia"] > P["arranque"])
    res = dict(
        P=P,
        M=M,
        ciclo=float(ciclo[okc].mean()),
        ciclo_p50=float(np.median(ciclo[okc])),
        ciclo_p95=float(np.quantile(ciclo[okc], 0.95)),
        faltante=int(M[M.dia_sim > P["arranque"]].faltante.sum()),
        dias_falta=int((M[M.dia_sim > P["arranque"]].faltante > 0).sum()),
    )
    if not full:
        return res
    res.update(
        A=A,
        S=S,
        INC=INC,
        hf=hf,
        grande_p=grande_p,
        DR=DR,
        fallo=fallo,
        farm=farm,
        BASE_SIM=BASE_SIM,
    )
    return res
