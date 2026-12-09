"""Generador de datos SINTÉTICOS (semilla fija). Ningún dato corresponde a operaciones reales de Beta.

Reglas usadas para generar:
- umbral de 45 min de corte a túnel; pérdida ~0,3 % por hora antes de enfriar;
- pulpa objetivo entre -0,5 °C y 0,5 °C;
- tasa de rechazo resultante dentro de la línea base estimada (3 % a 6 %).
Cadena: 2 lotes COSECHA → (MERGE) 1 lote PROCESO → (SPLIT) 2 PALLET → cajas → contenedor.
"Ahora" de la demo = AHORA: lo posterior no existe aún, así hay lotes en curso en cada etapa.
Cada lote tiene origen (fundo) y destino (mercado del programa de exportación).
Fase 1: la cadena se genera con ids legibles (alias) y, al final, `_identidad_y_trazabilidad` asigna lot_id (ULID con prefijo
de fundo), codigo_local, rol/fuente de cada evento, kg aportado, DO-04 y DO-07 con un generador aparte (no altera los datos del modelo).
Las horas se generan en hora de Lima y se guardan en UTC. Los roles, fuentes, plantas y códigos son supuestos [DE].
"""
from datetime import datetime, timedelta

import numpy as np
from sqlalchemy import insert
from sqlalchemy.orm import Session

from api.ids import lot_id as nuevo_lot_id
from api.models import (Caja, Contenedor, EventoLote, GenealogiaLote, LecturaTemperatura, Lote, ReferenciaLocal,
                        ResultadoCalidad)
from api.tiempo import LIMA

SEMILLA = 42
N_PROCESOS = 1000  # → 2 000 lotes de cosecha y 2 000 pallets
CAJAS_POR_PALLET = 12  # simplificado para la demo
PALLETS_POR_CONTENEDOR = 20
INICIO = datetime(2025, 9, 1, tzinfo=LIMA)
DIAS = 90
AHORA = INICIO + timedelta(days=DIAS + 1, hours=12)  # momento "actual" de la demo
N_EN_CURSO = 60  # cadenas cosechadas en las últimas horas (en proceso)
ETAPAS = ["E1", "E2", "E3", "E4", "E5", "E6", "E7"]
FUNDOS = {"Olmos": 25.0, "Pacora": 26.0, "Jayanca": 25.5, "Ica": 23.0}  # temperatura de campo base (sintética)
ESPERA_FUNDO = {"Olmos": 0.0, "Pacora": 0.08, "Jayanca": 0.04, "Ica": -0.05}  # desplazamiento log-espera
VARIEDADES = ["Variedad A", "Variedad B", "Variedad C"]
DESTINOS = ["Rotterdam, Países Bajos", "Filadelfia, EE. UU.", "Shanghái, China", "Southampton, Reino Unido"]
TUNELES = ["TUN-01", "TUN-02", "TUN-03"]
CAMARAS = ["CAM-01", "CAM-02", "CAM-03", "CAM-04"]

# Casos DEMO fijos: minutos a túnel, pulpa media en cámara, anomalía
# [DE] Supuestos de la demo sintética para los campos nuevos de la arquitectura
PLANTA = {"Olmos": "Planta Olmos", "Pacora": "Planta Olmos", "Jayanca": "Planta Olmos", "Ica": "Planta Ica"}
TIPO_EVENTO = {"E1": "COSECHA", "E2": "RECEPCION_PESAJE", "E3": "SELECCION", "E4": "CONTROL_CALIDAD",
               "E5": "EMPAQUE_PALETIZADO", "E6": "PREFRIO_CAMARA", "E7": "DESPACHO"}
ROL_ETAPA = {"E1": "Jefe de cosecha", "E2": "Operador de recepción", "E3": "Operador de selección", "E4": "STK-04 Calidad",
             "E5": "Operador de empaque", "E6": "STK-03 Supervisor de planta", "E7": "Operador de despacho"}
FUENTE_ETAPA = {"E1": "SRC-01", "E2": "SRC-02", "E3": "SRC-03", "E4": "APP-05", "E5": "SRC-04", "E6": "SRC-05", "E7": "SRC-06"}
FUENTE_LOTE = {"COSECHA": "SRC-01", "PROCESO": "SRC-02", "PALLET": "SRC-04"}
TIPO_EQUIPO = {"TUNEL": "SENSOR_TUNEL", "CAMARA": "SENSOR_CAMARA", "CONTENEDOR": "DATALOGGER_CONTENEDOR"}
N_REFERENCIAS_LOCALES = 40  # códigos locales ya aprobados por el Data Steward en la demo

CASOS_DEMO = {
    "DEMO-OK": dict(espera=30, pulpa=0.10, anomalia=None),
    "DEMO-ESPERA": dict(espera=120, pulpa=0.15, anomalia=None),
    "DEMO-FRIO": dict(espera=35, pulpa=2.0, anomalia=None),
    "DEMO-SENSOR": dict(espera=32, pulpa=0.10, anomalia="DESCALIBRADO"),
}


def _sig(x):
    return 1 / (1 + np.exp(-x))


def _resultado(rng, espera_min, pulpa, horas_fuera):
    """Verdad de campo sintética: riesgo sube con >45 min a túnel y pulpa fuera de rango."""
    exceso = max(0.0, pulpa - 0.5) + max(0.0, -0.5 - pulpa)
    logit = -4.3 + 0.05 * max(0.0, espera_min - 45) + 2.6 * exceso + 0.03 * horas_fuera
    rechazo = bool(rng.random() < _sig(logit))
    merma = 0.3 * espera_min / 60 + 0.8 * exceso + 0.02 * horas_fuera + rng.normal(0, 0.12)
    return rechazo, round(max(0.0, merma), 3)


class _Gen:
    def __init__(self):
        self.rng = np.random.default_rng(SEMILLA)
        self.lotes, self.gen, self.cajas, self.eventos, self.lecturas, self.conts = [], [], [], [], [], []
        self.pallets_por_despacho = []  # (despacho, pallet_id)

    def evento(self, lot_id, etapa, t, detalle=None, punto=None):
        self.eventos.append(dict(event_id=f"EV-{lot_id}-{etapa}", lot_id=lot_id, etapa=etapa, fecha_hora=t, detalle=detalle,
                                 punto=punto))

    def cadena(self, pid, fundo, variedad, dia, ids_pallet, destino, demo=None, t0=None):
        """Crea 2 cosechas → 1 proceso → pallets (ids_pallet). demo: dict de caso fijo para el único pallet."""
        rng = self.rng
        n_lotes = len(self.lotes)
        # Minutos de corte a túnel de cada pallet (se miden desde la primera cosecha)
        if demo:
            esperas = [float(demo["espera"])]
        else:
            esperas = [float(np.clip(rng.lognormal(np.log(36) + ESPERA_FUNDO[fundo], 0.45), 18, 220)) for _ in ids_pallet]
        e_min = min(esperas)
        if callable(t0):
            t0 = t0(e_min)  # en curso: se ubica según el avance deseado
        t0 = t0 or dia + timedelta(hours=float(rng.uniform(6, 12)))
        t_cos = [t0, t0 + timedelta(minutes=float(rng.uniform(0, 0.2 * e_min)))]
        cos_ids = [f"{pid}-C{i + 1}" if demo else f"COS-{pid[4:]}-{i + 1}" for i in range(2)]
        for cid, t in zip(cos_ids, t_cos):
            self.lotes.append(dict(lot_id=cid, tipo="COSECHA", fundo=fundo, variedad=variedad, fecha_hora=t,
                                   kg=round(float(rng.uniform(900, 1500)), 0)))
            self.evento(cid, "E1", t, f"Cosecha en fundo {fundo}")
        rec = t0 + timedelta(minutes=0.35 * e_min)
        sel = t0 + timedelta(minutes=0.5 * e_min)
        cal = t0 + timedelta(minutes=0.65 * e_min)
        proceso = dict(lot_id=pid, tipo="PROCESO", fundo=fundo, variedad=variedad, fecha_hora=rec, kg=None)
        self.lotes.append(proceso)
        for cid in cos_ids:
            self.gen.append(dict(padre=cid, hijo=pid, tipo="MERGE"))
        descarte = round(float(rng.uniform(2, 7)), 1)
        proceso["descarte_pct"] = descarte
        self.evento(pid, "E2", rec, "Recepción y pesaje")
        self.evento(pid, "E3", sel, f"Selección: descarte {descarte} %".replace(".", ","))
        self.evento(pid, "E4", cal, "Muestreo de calidad")

        for pal, espera in zip(ids_pallet, esperas):
            t_tun = t0 + timedelta(minutes=espera)
            t_emp = t0 + timedelta(minutes=0.85 * espera)
            self.gen.append(dict(padre=pid, hijo=pal, tipo="SPLIT"))
            self.evento(pal, "E5", t_emp, "Empaque y paletizado")
            tunel = TUNELES[int(rng.integers(len(TUNELES)))]
            camara = CAMARAS[int(rng.integers(len(CAMARAS)))]
            self.evento(pal, "E6", t_tun, f"Ingreso a prefrío {tunel} → {camara}", punto=tunel)

            # Temperatura de pulpa en cámara
            if demo:
                pulpa = demo["pulpa"]
            elif rng.random() < 0.08:
                pulpa = float(rng.uniform(0.8, 2.6))  # cámara con problemas
            else:
                pulpa = float(rng.normal(0.12, 0.2))
            t_campo = FUNDOS[fundo] + rng.normal(0, 1.5) + 0.02 * espera
            h_tun = 4
            h_cam = 40 if demo else int(rng.integers(10, 31))
            lect = []
            t = t_tun
            for h in range(h_tun):
                v = pulpa + (t_campo - pulpa) * np.exp(-0.9 * h) + rng.normal(0, 0.2)
                lect.append([tunel, "TUNEL", v, t + timedelta(hours=h)])
            t = t_tun + timedelta(hours=h_tun)
            for h in range(h_cam):
                lect.append([camara, "CAMARA", pulpa + rng.normal(0, 0.12), t + timedelta(hours=h + 1)])
            t_desp = t + timedelta(hours=h_cam + 1)
            self.evento(pal, "E7", t_desp, "Despacho")
            for h in range(4):
                lect.append(["CONT", "CONTENEDOR", pulpa + 0.1 + rng.normal(0, 0.1), t_desp + timedelta(hours=h + 1)])

            # Anomalías inyectadas a propósito
            cam_idx = [i for i, l in enumerate(lect) if l[1] == "CAMARA"]
            tipo_anom = demo["anomalia"] if demo else None
            if not demo:
                r = rng.random()
                tipo_anom = ("PEGADO" if r < 0.03 else "IMPOSIBLE" if r < 0.045 else "HUECO" if r < 0.075
                             else "RUIDOSO" if r < 0.095 else None)
            if tipo_anom == "PEGADO":
                i0 = cam_idx[int(rng.integers(0, len(cam_idx) - 8))]
                for i in range(i0 + 1, i0 + 8):
                    lect[i][2] = lect[i0][2]
            elif tipo_anom == "IMPOSIBLE":
                i = cam_idx[int(rng.integers(len(cam_idx)))]
                lect[i][2] = float(rng.choice([85.0, -40.0]))
            elif tipo_anom == "HUECO":
                i0 = cam_idx[int(rng.integers(0, len(cam_idx) - 6))]
                for i in range(i0, i0 + int(rng.integers(3, 6))):
                    lect[i][2] = None
            elif tipo_anom == "RUIDOSO":  # sensor errático: valores posibles pero con saltos (solo lo ve Isolation Forest)
                for i in cam_idx[len(cam_idx) // 2:]:
                    lect[i][2] = lect[i][2] + float(rng.normal(0, 1.0))
            elif tipo_anom == "DESCALIBRADO":
                for i in cam_idx[6:16]:
                    lect[i][2] = -4.8  # sensor descalibrado y fijo

            horas_fuera = 0
            for eq, punto, v, tl in lect:
                if v is None:
                    estado = "SIN_DATO"
                elif v < -3 or v > 40 or (punto != "TUNEL" and not -0.5 <= v <= 0.5):
                    estado = "FUERA_RANGO"
                else:
                    estado = "OK"
                if punto == "CAMARA" and estado == "FUERA_RANGO" and -3 <= v <= 40:
                    horas_fuera += 1
                self.lecturas.append(dict(lot_id=pal, equipo_id=eq, punto=punto,
                                          valor_c=None if v is None else round(float(v), 2),
                                          ocurrido_en=tl, estado=estado))

            rechazo, merma = _resultado(rng, espera, pulpa, horas_fuera)
            self.lotes.append(dict(lot_id=pal, tipo="PALLET", fundo=fundo, variedad=variedad, fecha_hora=t_emp,
                                   kg=CAJAS_POR_PALLET * 2.0,
                                   resultado_rechazo=None if demo else rechazo,
                                   merma_real_pct=None if demo else merma))
            for k in range(CAJAS_POR_PALLET):
                cid = f"{pal}-CJ{k + 1:02d}" if demo else f"CAJ-{pal[4:]}-{k + 1:02d}"
                self.cajas.append(dict(caja_id=cid, pallet_id=pal, peso_kg=2.0))
            self.pallets_por_despacho.append((t_desp, pal, destino))
        for l in self.lotes[n_lotes:]:
            l["destino"] = destino


def generar(session: Session) -> dict:
    g = _Gen()
    rng = g.rng
    fundos = list(FUNDOS)
    elegir = lambda xs: xs[int(rng.integers(len(xs)))]
    for i in range(N_PROCESOS):
        dia = INICIO + timedelta(days=int(i * DIAS / N_PROCESOS))
        g.cadena(f"PRO-{i + 1:05d}", elegir(fundos), elegir(VARIEDADES), dia,
                 [f"PAL-{i + 1:05d}-A", f"PAL-{i + 1:05d}-B"], elegir(DESTINOS))
    dia_demo = INICIO + timedelta(days=DIAS)
    for nombre, caso in CASOS_DEMO.items():
        # Cosechados hace 34 h: hoy están en cámara (E6), a la espera de la decisión de Calidad
        g.cadena(f"{nombre}-P", "Olmos", VARIEDADES[0], dia_demo, [nombre], DESTINOS[0], demo=caso,
                 t0=AHORA - timedelta(hours=34))
    # Cadenas en curso: la mitad repartida entre E1 y E5 (fracción del tiempo a túnel), la otra en cámara (E6)
    avance = [0.15, 0.42, 0.57, 0.75, 0.92]
    for k in range(N_EN_CURSO):
        i = N_PROCESOS + k
        if k < N_EN_CURSO // 2:
            frac = avance[k % len(avance)]
            t0 = lambda e, f=frac: AHORA - timedelta(minutes=f * e)
        else:
            t0 = AHORA - timedelta(hours=float(rng.uniform(1.5, 28)))
        g.cadena(f"PRO-{i + 1:05d}", elegir(fundos), elegir(VARIEDADES), None,
                 [f"PAL-{i + 1:05d}-A", f"PAL-{i + 1:05d}-B"], elegir(DESTINOS), t0=t0)

    # Recorte a "ahora": lo que ocurre después todavía no existe
    g.lotes = [l for l in g.lotes if l["fecha_hora"] <= AHORA]
    vivos = {l["lot_id"] for l in g.lotes}
    g.gen = [x for x in g.gen if x["padre"] in vivos and x["hijo"] in vivos]
    g.cajas = [c for c in g.cajas if c["pallet_id"] in vivos]
    g.eventos = [e for e in g.eventos if e["fecha_hora"] <= AHORA and e["lot_id"] in vivos]
    g.lecturas = [x for x in g.lecturas if x["ocurrido_en"] <= AHORA and x["lot_id"] in vivos]

    # Contenedores: pallets despachados, agrupados por destino y orden de despacho
    asign = {}
    despachados = sorted(p for p in g.pallets_por_despacho if p[0] <= AHORA and p[1] in vivos)
    n = 0
    for destino in DESTINOS:
        grupo_d = [p for p in despachados if p[2] == destino]
        for j in range(0, len(grupo_d), PALLETS_POR_CONTENEDOR):
            grupo = grupo_d[j:j + PALLETS_POR_CONTENEDOR]
            n += 1
            cid = f"CONT-{n:04d}"
            g.conts.append(dict(contenedor_id=cid, destino=destino, fecha_hora=grupo[-1][0]))
            for _, pal, _ in grupo:
                asign[pal] = cid

    # Etapa actual: la más avanzada alcanzada por el lote o por sus descendientes
    propia = {}
    for e in g.eventos:
        propia[e["lot_id"]] = max(propia.get(e["lot_id"], "E1"), e["etapa"])
    hijos = {}
    for x in g.gen:
        hijos.setdefault(x["padre"], []).append(x["hijo"])

    def etapa(lot):
        return max([propia.get(lot, "E1")] + [etapa(h) for h in hijos.get(lot, [])])

    for l in g.lotes:
        despachado = l["lot_id"] in asign
        if l["tipo"] == "PALLET" and not despachado:
            l["resultado_rechazo"] = None  # en curso: aún sin resultado final
            l["merma_real_pct"] = None
        l.setdefault("resultado_rechazo", None)
        l.setdefault("merma_real_pct", None)
        if propia.get(l["lot_id"], "E1") < "E3":  # aún no pasa por selección: no hay descarte medido
            l["descarte_pct"] = None
        l.setdefault("descarte_pct", None)
        l["contenedor_id"] = asign.get(l["lot_id"])
        l["etapa_actual"] = etapa(l["lot_id"])
    for l in g.lecturas:
        if l["equipo_id"] == "CONT":
            l["equipo_id"] = asign.get(l["lot_id"], "CONT")

    extra = _identidad_y_trazabilidad(g, asign)

    session.execute(insert(Contenedor), g.conts)
    session.execute(insert(Lote), g.lotes)
    session.execute(insert(EventoLote), g.eventos)
    session.execute(insert(GenealogiaLote), g.gen)  # después de los eventos: referencia event_id
    session.execute(insert(Caja), g.cajas)
    for k in range(0, len(g.lecturas), 5000):
        session.execute(insert(LecturaTemperatura), g.lecturas[k:k + 5000])
    session.execute(insert(ResultadoCalidad), g.calidad)
    session.execute(insert(ReferenciaLocal), g.referencias)
    session.commit()
    pallets = [l for l in g.lotes if l["tipo"] == "PALLET" and l["resultado_rechazo"] is not None]
    en_curso = sum(1 for l in g.lotes if l["etapa_actual"] != "E7")
    return dict(lotes=len(g.lotes), en_curso=en_curso, cajas=len(g.cajas), lecturas=len(g.lecturas), contenedores=len(g.conts),
                resultados_calidad=len(g.calidad), referencias_locales=len(g.referencias), **extra,
                tasa_rechazo=round(100 * np.mean([p["resultado_rechazo"] for p in pallets]), 2))


def _identidad_y_trazabilidad(g: "_Gen", asign: dict) -> dict:
    """Fase 1 (DO-01..DO-07). Trabaja con un generador aparte: no cambia la secuencia aleatoria de los datos del modelo.

    Asigna lot_id (ULID con prefijo de fundo) y conserva el id anterior como alias_id; agrega codigo_local, planta, jabas, fuente,
    rol/fuente/registro de cada evento, kg aportado en la genealogía, resultados de Calidad (DO-04) y referencias locales (DO-07).
    """
    rid = np.random.default_rng(SEMILLA + 1)
    ahora = AHORA
    por_alias = {l["lot_id"]: l for l in g.lotes}

    # --- Masas: el lote de proceso junta las cosechas (MERGE); kg_aportado = lo que cada padre entrega al hijo
    kg_proceso = {}
    for x in g.gen:
        padre, hijo = por_alias[x["padre"]], por_alias[x["hijo"]]
        x["kg_aportado"] = padre["kg"] if x["tipo"] == "MERGE" else hijo["kg"]
        if x["tipo"] == "MERGE":
            kg_proceso[hijo["lot_id"]] = kg_proceso.get(hijo["lot_id"], 0.0) + (padre["kg"] or 0.0)
    for alias, kg in kg_proceso.items():
        por_alias[alias]["kg"] = kg

    # --- Identidad: lot_id ULID (único e inmutable), codigo_local (lo escrito en origen) y alias_id (id anterior)
    nuevo, usados, secuencia = {}, set(), {}
    for l in g.lotes:
        while True:
            azar = (int(rid.integers(0, 1 << 40)) << 40) | int(rid.integers(0, 1 << 40))
            lid = nuevo_lot_id(l["fundo"], l["fecha_hora"], azar)
            if lid not in usados:
                break
        usados.add(lid)
        nuevo[l["lot_id"]] = lid
        l["alias_id"] = l["lot_id"]
        l["codigo_local"] = None
        if l["tipo"] == "COSECHA":
            clave = (l["fundo"], l["fecha_hora"].astimezone(LIMA).date())
            secuencia[clave] = secuencia.get(clave, 0) + 1
            l["codigo_local"] = f"{l['fundo'][:3].upper()}-{clave[1]:%d%m}-{secuencia[clave]:02d}"
            l["n_jabas"] = int(round((l["kg"] or 0) / 4))  # [DE] ~4 kg por jaba
        else:
            l["n_jabas"] = None
        l["planta"] = PLANTA[l["fundo"]]
        l["fuente"] = FUENTE_LOTE[l["tipo"]]
        l["registrado_por"] = "sintetico"
    for l in g.lotes:
        if l["tipo"] == "PROCESO":  # jabas del proceso = jabas de las cosechas que se unieron
            l["n_jabas"] = sum(por_alias[x["padre"]]["n_jabas"] or 0 for x in g.gen if x["hijo"] == l["alias_id"])
        l["fecha_creacion"] = l.pop("fecha_hora")
        l["lot_id"] = nuevo[l["alias_id"]]

    # --- Eventos: rol, fuente, registro (siempre después de ocurrir) y contenedor del despacho
    despacho = {}
    for e in g.eventos:
        alias = e["lot_id"]
        lag = timedelta(minutes=float(rid.uniform(1, 20)))
        e.update(lot_id=nuevo[alias], event_id=f"EV-{nuevo[alias]}-{e['etapa']}", tipo_evento=TIPO_EVENTO[e["etapa"]],
                 ocurrido_en=e.pop("fecha_hora"), rol_responsable=ROL_ETAPA[e["etapa"]], fuente=FUENTE_ETAPA[e["etapa"]],
                 contenedor_id=asign.get(alias) if e["etapa"] == "E7" else None, merma_kg=None, tipo_merma=None)
        e["registrado_en"] = min(ahora, e["ocurrido_en"] + lag)
        if e["etapa"] == "E7":
            despacho[alias] = e["ocurrido_en"]

    # --- Genealogía: el evento que la origina (E2 del proceso = MERGE; E5 del pallet = SPLIT)
    for x in g.gen:
        etapa_ev = "E2" if x["tipo"] == "MERGE" else "E5"
        x["event_id"] = f"EV-{nuevo[x['hijo']]}-{etapa_ev}"
        x["padre"], x["hijo"] = nuevo[x["padre"]], nuevo[x["hijo"]]

    for c in g.cajas:
        c["pallet_id"] = nuevo[c["pallet_id"]]
    for r in g.lecturas:
        r["tipo_equipo"] = TIPO_EQUIPO[r["punto"]]
        r["zona"] = r["punto"]
        r["contenedor_id"] = asign.get(r["lot_id"]) if r["punto"] == "CONTENEDOR" else None
        r["lot_id"] = nuevo[r["lot_id"]]
    planta_cont = {}
    for alias, cid in asign.items():
        planta_cont.setdefault(cid, PLANTA[por_alias[alias]["fundo"]])
    for k, c in enumerate(g.conts, 1):
        c["planta"], c["booking"] = planta_cont.get(c["contenedor_id"]), f"BKG-{k:05d}"

    # --- DO-04 (solo lectura en la app): decide STK-04 fuera de ella. Sin fila = SIN RESULTADO (no se inventan PENDIENTE sin aprobador)
    g.calidad = []

    def calidad(alias, estado, cuando, obs):
        g.calidad.append(dict(qa_id=f"QA-S{len(g.calidad) + 1:05d}", lot_id=nuevo[alias], estado=estado, version=1, decidido_en=cuando, decidido_por="calidad",
                              decidido_rol="STK-04", brix=round(float(rid.uniform(11, 15)), 1),
                              firmeza=round(float(rid.uniform(150, 230)), 0), observacion=obs))
    for l in g.lotes:
        if l["tipo"] == "PALLET" and l["alias_id"] in despacho:
            rechazado = bool(l["resultado_rechazo"])
            calidad(l["alias_id"], "RECHAZADO" if rechazado else "LIBERADO", despacho[l["alias_id"]] - timedelta(hours=2),
                    "Inspección final (sintética)")
    # Lotes de proceso retenidos en cámara: HOLD que heredarán sus pallets (GR-05, Fase 4)
    retenidos = [l for l in g.lotes if l["tipo"] == "PROCESO" and l["etapa_actual"] == "E6" and not l["alias_id"].startswith("DEMO")][:5]
    for l in retenidos:
        calidad(l["alias_id"], "HOLD", ahora - timedelta(minutes=30), "Retención preventiva (sintética)")

    # --- DO-07: correspondencias ya aprobadas por el Data Steward (el resto se sugiere con AI-M03, Fase 9)
    g.referencias = [dict(codigo_local=l["codigo_local"], fuente="SRC-01", lot_id=l["lot_id"], aprobado_por="data_steward",
                          aprobado_en=min(ahora, l["fecha_creacion"] + timedelta(days=1)))
                     for l in [x for x in g.lotes if x["tipo"] == "COSECHA"][:N_REFERENCIAS_LOCALES]]
    return dict(prefijos_fundo=sorted({l["lot_id"].split("-")[0] for l in g.lotes}))
