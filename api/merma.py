"""Fase 8 · KPI de merma y rechazo con UNA fórmula (GAP-B05 · SM-06). Solo lectura.

  % merma   = Σ merma_kg ÷ Σ kg cosechados
  % rechazo = kg de lotes RECHAZADO ÷ kg cosechados

- merma_kg y su tipo (M1–M4) y etapa (E1–E7) salen de los EVENTOS importados (medido). Los datos sintéticos no traen merma_kg: su reparto
  por etapa del Panel («¿Dónde se pierde la fruta?») usa 0,3 %/h antes de enfriar y está rotulado «estimado [DE]».
- RECHAZADO = estado de Calidad efectivo (DO-04, decidido por STK-04); cada kg se cuenta una vez: se toma el lote más alto de la cadena.
- Atribución a fundo por la genealogía: la merma o el rechazo de un lote de proceso o pallet se reparte entre los fundos de sus lotes de cosecha
  según el kg_aportado de cada padre (si falta el kg, a partes iguales). Un lote sin padre queda como «sin origen (huérfano)».
"""
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from api import estado
from api.models import EventoLote, GenealogiaLote, Lote

SIN_ORIGEN = "sin origen (huérfano)"
ETAPAS = [f"E{i}" for i in range(1, 8)]
TIPOS = ["M1", "M2", "M3", "M4"]
# Rótulos y etapa donde se origina cada tipo, según A-06.
TIPO_INFO = {
    "M1": dict(nombre="Pérdida de peso", etapas=["E1", "E2", "E5", "E6"]),
    "M2": dict(nombre="Descarte por calibre o defectos", etapas=["E3"]),
    "M3": dict(nombre="Retención por inocuidad", etapas=["E4"]),
    "M4": dict(nombre="Rechazo o devolución en destino", etapas=["E7"]),
}


def _pct(x, d):
    return round(100 * x / d, 2) if d else None


def kpi(s: Session) -> dict:
    lotes = {l.lot_id: l for l in s.scalars(select(Lote).where(Lote.import_id.is_not(None)))}
    cosechados = {i: l for i, l in lotes.items() if l.tipo == "COSECHA"}
    kg_cosechados = sum(l.kg or 0 for l in cosechados.values())
    aristas = defaultdict(list)  # hijo → [(padre, kg_aportado)]
    for p, h, kg in s.execute(select(GenealogiaLote.padre, GenealogiaLote.hijo, GenealogiaLote.kg_aportado).where(GenealogiaLote.import_id.is_not(None))):
        aristas[h].append((p, kg))
    cache: dict[str, dict] = {}

    def origen(lot, en_curso=()):
        """{lote de cosecha: fracción} que aporta a `lot` (suma 1)."""
        if lot in cache:
            return cache[lot]
        if lot in cosechados:
            r = {lot: 1.0}
        elif not aristas.get(lot) or lot in en_curso:
            r = {SIN_ORIGEN: 1.0}
        else:
            padres = aristas[lot]
            total = sum(kg or 0 for _, kg in padres)
            peso = {p: ((kg or 0) / total if total else 1 / len(padres)) for p, kg in padres}
            r = defaultdict(float)
            for p, w in peso.items():
                for c, f in origen(p, (*en_curso, lot)).items():
                    r[c] += w * f
            r = dict(r)
        cache[lot] = r
        return r

    def por_fundo(pares):  # [(lote, kg)] → {fundo: kg}
        out = defaultdict(float)
        for lot, kg in pares:
            for c, f in origen(lot).items():
                out[SIN_ORIGEN if c == SIN_ORIGEN else cosechados[c].fundo] += kg * f
        return out

    # ---- merma medida (eventos importados con merma_kg)
    evs = [e for e in s.scalars(select(EventoLote).where(EventoLote.import_id.is_not(None), EventoLote.merma_kg.is_not(None))) if e.lot_id in lotes]
    merma_kg = sum(e.merma_kg for e in evs)
    por_etapa = {et: round(sum(e.merma_kg for e in evs if e.etapa == et), 2) for et in ETAPAS}
    por_tipo = {t: round(sum(e.merma_kg for e in evs if (e.tipo_merma or "").upper() == t), 2) for t in TIPOS}
    sin_tipo = round(sum(e.merma_kg for e in evs if (e.tipo_merma or "").upper() not in TIPOS), 2)
    matriz = {et: {t: round(sum(e.merma_kg for e in evs if e.etapa == et and (e.tipo_merma or "").upper() == t), 2) for t in TIPOS} for et in ETAPAS}
    merma_fundo = por_fundo([(e.lot_id, e.merma_kg) for e in evs])

    # ---- rechazo: lotes con estado de Calidad efectivo RECHAZADO, sin contar dos veces la cadena
    a = estado.analizar(s, solo_importado=True)
    rechazados = {l for l in lotes if (e := estado.estado_de(a, l))["estado"] == "RECHAZADO" and not e["heredado"]}
    ancestros_de = lambda l: {p for p, _ in aristas.get(l, [])}  # noqa: E731

    def tiene_ancestro_rechazado(l):
        pila, visto = list(ancestros_de(l)), set()
        while pila:
            x = pila.pop()
            if x in visto:
                continue
            visto.add(x)
            if x in rechazados:
                return True
            pila.extend(ancestros_de(x))
        return False
    contados = sorted(l for l in rechazados if not tiene_ancestro_rechazado(l))
    rechazo_kg = sum(lotes[l].kg or 0 for l in contados)
    rechazo_fundo = por_fundo([(l, lotes[l].kg or 0) for l in contados])

    cosecha_fundo = defaultdict(float)
    for l in cosechados.values():
        cosecha_fundo[l.fundo] += l.kg or 0
    fundos = sorted(set(cosecha_fundo) | set(merma_fundo) | set(rechazo_fundo))
    return dict(
        alcance="Datos importados (merma_kg y estados de Calidad medidos). Los sintéticos no traen merma_kg.",
        formulas=dict(merma="% merma = Σ merma_kg ÷ Σ kg cosechados", rechazo="% rechazo = kg de lotes RECHAZADO ÷ kg cosechados",
                      atribucion="Por la genealogía, según el kg_aportado de cada padre"),
        kg_cosechados=round(kg_cosechados, 2), merma_kg=round(merma_kg, 2), pct_merma=_pct(merma_kg, kg_cosechados),
        rechazo_kg=round(rechazo_kg, 2), pct_rechazo=_pct(rechazo_kg, kg_cosechados), lotes_rechazados=contados,
        por_etapa=[dict(etapa=et, merma_kg=por_etapa[et], pct=_pct(por_etapa[et], kg_cosechados)) for et in ETAPAS],
        por_tipo=[dict(tipo=t, nombre=TIPO_INFO[t]["nombre"], etapas=TIPO_INFO[t]["etapas"], merma_kg=por_tipo[t], pct=_pct(por_tipo[t], kg_cosechados)) for t in TIPOS],
        merma_sin_tipo_kg=sin_tipo,
        fuera_de_etapa=[dict(etapa=et, tipo=t, merma_kg=matriz[et][t]) for et in ETAPAS for t in TIPOS if matriz[et][t] and et not in TIPO_INFO[t]["etapas"]],
        matriz=matriz,
        por_fundo=[dict(fundo=f, kg_cosechados=round(cosecha_fundo.get(f, 0), 2), merma_kg=round(merma_fundo.get(f, 0), 2),
                        pct_merma=_pct(merma_fundo.get(f, 0), cosecha_fundo.get(f, 0)), rechazo_kg=round(rechazo_fundo.get(f, 0), 2),
                        pct_rechazo=_pct(rechazo_fundo.get(f, 0), cosecha_fundo.get(f, 0))) for f in fundos],
        estimado=dict(rotulo="estimado [DE]", detalle="El Panel («¿Dónde se pierde la fruta?») reparte la pérdida de los datos sintéticos con el supuesto "
                                                       "de 0,3 % por hora antes de enfriar: es una estimación, no una medición."),
        eventos_con_merma=len(evs),
    )
