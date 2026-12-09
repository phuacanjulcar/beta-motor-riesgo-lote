import { Link } from "react-router-dom";
import { fecha, etiqueta } from "../api";

// Fase 5 · Trazabilidad completa (C1–C7 · GR-03 · DQ-02 · SM-01). Solo lectura.
interface Ref { lot_id: string; alias_id: string | null; codigo_local: string | null; tipo: string; etapa_actual: string; kg: number | null }
interface Nodo extends Ref { nivel: number; relacion: string | null; kg_aportado: number | null; unido_a: string | null; event_id: string | null }
interface Tramo {
  zona: string; punto: string | null; desde: string | null; hasta: string | null; fuente: string; lecturas: number; validas: number;
  minimo: number | null; maximo: number | null; minutos_sobre_umbral: number | null; umbral_c: number; equipos: string[]; hora_sin_zona: number;
}
export interface TrazabilidadT {
  ancestros: Nodo[]; descendientes: Nodo[]; cosechas_origen: Nodo[];
  linea_tiempo: { event_id: string; lot_id: string; lote: string | null; etapa: string; tipo_evento: string | null; ocurrido_en: string; rol: string | null;
                  fuente: string | null; punto: string | null; contenedor_id: string | null; merma_kg: number | null; tipo_merma: string | null }[];
  etapas: { cubiertas: string[]; faltantes: string[]; completo: boolean };
  contenedores: { contenedor_id: string; destino: string; booking: string | null; fecha_despacho: string; termoregistros: string | null }[];
  huerfano: { es: boolean; regla: string | null; motivo: string | null };
  cadena_frio: { pallet: Ref; tramos: Tramo[]; tiene_lecturas: boolean;
                 alertas: { tipo: string; descripcion: string; estado: string; fecha_hora: string }[];
                 excepciones: { excepcion_id: string; tipo: string; estado: string | null; detalle: string | null }[] }[];
  sm01: { ms: number; objetivo_min: number; cumple: boolean };
}

const n1 = (x: number | null, u = "") => (x === null ? "—" : `${x.toFixed(1).replace(".", ",")}${u}`);
const nombre = (x: Ref) => x.codigo_local || etiqueta(x);

function Lista({ titulo, items }: { titulo: string; items: Nodo[] }) {
  return (
    <div className="tarjeta p-4">
      <h3 className="font-bold text-tinta">{titulo} ({items.length})</h3>
      {!items.length ? <p className="mt-1 text-sm text-slate-500">Ninguno.</p> : (
        <ul className="mt-2 divide-y divide-hoja-100 text-sm">
          {items.map((x) => (
            <li key={x.lot_id} className="flex flex-wrap items-center gap-x-3 py-1.5">
              <Link to={`/lotes/${x.lot_id}`} className="font-semibold text-arandano-700 hover:underline" title={x.lot_id}>{nombre(x)}</Link>
              <span className="text-xs text-slate-500">{x.tipo} · nivel {x.nivel} · {x.relacion ?? ""}</span>
              {x.kg_aportado != null && <span className="text-xs">aporta {x.kg_aportado.toLocaleString("es-PE")} kg</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function Trazabilidad({ t }: { t: TrazabilidadT }) {
  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-xl font-bold text-tinta">Trazabilidad</h2>
        <span className={`rounded-full px-3 py-1 text-xs font-semibold ${t.sm01.cumple ? "bg-hoja-50 text-hoja-800" : "bg-rojo-bg text-rojo-fg"}`}
          title="SM-01: reconstruir el historial de un lote en ≤ 35 min">
          SM-01 · consulta resuelta en {t.sm01.ms.toLocaleString("es-PE", { maximumFractionDigits: 1 })} ms (objetivo ≤ {t.sm01.objetivo_min} min)
        </span>
        <span className={`rounded-full px-3 py-1 text-xs font-semibold ${t.etapas.completo ? "bg-hoja-50 text-hoja-800" : "bg-ambar-bg text-ambar-fg"}`}>
          Etapas cubiertas {t.etapas.cubiertas.length}/7{t.etapas.faltantes.length ? ` · faltan ${t.etapas.faltantes.join(", ")}` : ""}
        </span>
      </div>

      {t.huerfano.es && (
        <div className="rounded-xl border-2 border-rojo-fg bg-rojo-bg p-3 text-sm text-rojo-fg">
          <strong>Huérfano · {t.huerfano.regla}.</strong> {t.huerfano.motivo}
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <Lista titulo="Ancestros (GR-03)" items={t.ancestros} />
        <Lista titulo="Descendientes (GR-03)" items={t.descendientes} />
      </div>

      <div className="tarjeta p-4">
        <h3 className="font-bold text-tinta">Lotes de cosecha de origen ({t.cosechas_origen.length})</h3>
        <div className="mt-2 overflow-x-auto">
          <table className="w-full min-w-[480px] text-sm">
            <thead className="bg-hoja-50 text-left"><tr className="etiqueta"><th className="px-3 py-1.5">Lote</th><th className="px-3 py-1.5 text-right">kg del lote</th><th className="px-3 py-1.5 text-right">kg aportado</th></tr></thead>
            <tbody className="divide-y divide-hoja-100">
              {t.cosechas_origen.map((x) => (
                <tr key={x.lot_id}><td className="px-3 py-1.5"><Link to={`/lotes/${x.lot_id}`} className="font-semibold text-arandano-700 hover:underline" title={x.lot_id}>{nombre(x)}</Link></td>
                  <td className="px-3 py-1.5 text-right tabular-nums">{x.kg?.toLocaleString("es-PE") ?? "—"}</td>
                  <td className="px-3 py-1.5 text-right tabular-nums">{x.kg_aportado?.toLocaleString("es-PE") ?? "—"}</td></tr>
              ))}
              {!t.cosechas_origen.length && <tr><td colSpan={3} className="px-3 py-3 text-center text-slate-500">Sin lotes de cosecha enlazados.</td></tr>}
            </tbody>
          </table>
        </div>
        {t.contenedores.map((c) => (
          <p key={c.contenedor_id} className="mt-2 text-sm text-slate-700">
            Contenedor <Link className="font-semibold text-arandano-700 hover:underline" to={`/lotes?q=${c.contenedor_id}&tipo=TODOS`}>{c.contenedor_id}</Link> → {c.destino}
            {c.booking ? ` · booking ${c.booking}` : ""} · despachado {fecha(c.fecha_despacho)}
          </p>
        ))}
      </div>

      {t.cadena_frio.map((cf) => (
        <div key={cf.pallet.lot_id} className="tarjeta p-4">
          <h3 className="font-bold text-tinta">Cadena de frío · {nombre(cf.pallet)}</h3>
          <div className="mt-2 overflow-x-auto">
            <table className="w-full min-w-[640px] text-sm">
              <thead className="bg-hoja-50 text-left"><tr className="etiqueta">
                <th className="px-3 py-1.5">Tramo</th><th className="px-3 py-1.5">Punto</th><th className="px-3 py-1.5">Desde</th>
                <th className="px-3 py-1.5 text-right">Mín</th><th className="px-3 py-1.5 text-right">Máx</th>
                <th className="px-3 py-1.5 text-right">Min sobre {n1(cf.tramos[0]?.umbral_c ?? 2, " °C")}</th><th className="px-3 py-1.5 text-right">Lecturas</th></tr></thead>
              <tbody className="divide-y divide-hoja-100">
                {cf.tramos.map((r, i) => (
                  <tr key={i}><td className="px-3 py-1.5 font-semibold">{r.zona}</td><td className="px-3 py-1.5 font-mono text-xs">{r.punto}</td>
                    <td className="px-3 py-1.5 whitespace-nowrap">{r.desde ? fecha(r.desde) : "—"}</td>
                    <td className="px-3 py-1.5 text-right tabular-nums">{n1(r.minimo, " °C")}</td><td className="px-3 py-1.5 text-right tabular-nums">{n1(r.maximo, " °C")}</td>
                    <td className={`px-3 py-1.5 text-right tabular-nums ${r.minutos_sobre_umbral ? "font-bold text-ambar-fg" : ""}`}>{n1(r.minutos_sobre_umbral)}</td>
                    <td className="px-3 py-1.5 text-right tabular-nums">{r.validas}{r.hora_sin_zona ? <span className="text-xs text-ambar-fg" title="hora sin zona: se supuso hora de Lima [DE]"> ({r.hora_sin_zona} sin zona)</span> : null}</td></tr>
                ))}
                {!cf.tramos.length && <tr><td colSpan={7} className="px-3 py-3 text-center text-slate-500">Sin eventos de túnel, cámara o contenedor ni lecturas para este pallet.</td></tr>}
              </tbody>
            </table>
          </div>
          <p className="mt-2 text-xs text-slate-500">
            {cf.tramos[0]?.fuente.includes("deducido") ? "Las lecturas importadas no traen lote: se asignan al pallet por el punto y las horas de sus eventos E6/E7 [DE]. " : ""}
            «Min sobre umbral» es informativo; la regla de alerta (&gt; 2,0 °C durante ≥ 15 min en cámara o contenedor) llega en la Fase 6.
          </p>
          {cf.alertas.map((a, i) => <p key={i} className="mt-1 text-sm text-ambar-fg">Alerta {a.tipo} ({a.estado}): {a.descripcion}</p>)}
          {cf.excepciones.map((x) => <p key={x.excepcion_id} className="mt-1 text-sm text-slate-700">Excepción operativa {x.excepcion_id} · {x.tipo}{x.estado ? ` (${x.estado})` : ""}: {x.detalle}</p>)}
        </div>
      ))}

      <div className="tarjeta p-4">
        <h3 className="font-bold text-tinta">Línea de tiempo del linaje ({t.linea_tiempo.length} eventos)</h3>
        <div className="mt-2 max-h-96 overflow-auto">
          <table className="w-full min-w-[640px] text-sm">
            <thead className="sticky top-0 bg-hoja-50 text-left"><tr className="etiqueta">
              <th className="px-3 py-1.5">Cuándo</th><th className="px-3 py-1.5">Etapa</th><th className="px-3 py-1.5">Lote</th><th className="px-3 py-1.5">Evento</th>
              <th className="px-3 py-1.5">Rol</th><th className="px-3 py-1.5">Fuente</th><th className="px-3 py-1.5">Punto</th></tr></thead>
            <tbody className="divide-y divide-hoja-100">
              {t.linea_tiempo.map((e) => (
                <tr key={e.event_id}><td className="px-3 py-1.5 whitespace-nowrap">{fecha(e.ocurrido_en)}</td><td className="px-3 py-1.5">{e.etapa}</td>
                  <td className="px-3 py-1.5 text-xs">{e.lote}</td><td className="px-3 py-1.5 text-xs">{e.tipo_evento}</td>
                  <td className="px-3 py-1.5 text-xs">{e.rol ?? "—"}</td><td className="px-3 py-1.5 text-xs">{e.fuente ?? "—"}</td>
                  <td className="px-3 py-1.5 font-mono text-xs">{e.contenedor_id ?? e.punto ?? ""}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
