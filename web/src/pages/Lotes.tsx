import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, fecha, pct } from "../api";
import Semaforo from "../components/Semaforo";
import { CalidadResumen, EstadoCalidad } from "../components/EstadoCalidad";
import { EtapaChip } from "../components/Etapas";

interface Item {
  lot_id: string; alias_id: string | null; fundo: string; variedad: string; fecha_hora: string; prob_rechazo: number | null; merma_pct: number | null; tipo: string; codigo_local: string | null; riesgo: string;
  estado_calidad: CalidadResumen; semaforo: string | null; razon_principal: string | null; alertas_abiertas: number; dato_confiable: boolean;
  etapa_actual: string; destino: string | null;
}
interface Pagina { total: number; page: number; size: number; items: Item[] }

const DEMOS = ["DEMO-OK", "DEMO-ESPERA", "DEMO-FRIO", "DEMO-SENSOR"];

export default function Lotes() {
  const [sp, setSp] = useSearchParams();
  const [d, setD] = useState<Pagina | null>(null);
  const [error, setError] = useState("");
  const [buscar, setBuscar] = useState(sp.get("q") ?? "");
  const page = Number(sp.get("page") ?? 1);

  useEffect(() => {
    const p = new URLSearchParams(sp);
    p.set("size", "20");
    setD(null);
    api<Pagina>(`/lotes?${p}`).then(setD).catch((e) => setError(e.message));
  }, [sp]);

  const poner = (k: string, v: string) => {
    const p = new URLSearchParams(sp);
    if (v) p.set(k, v);
    else p.delete(k);
    if (k !== "page") p.delete("page");
    setSp(p);
  };
  const paginas = d ? Math.max(1, Math.ceil(d.total / d.size)) : 1;

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold text-tinta">Lotes</h1>
        <p className="text-sm text-slate-500">Brechas que atiende: GAP-B01 (lot_id) · GAP-B02 (linaje) · GAP-D01 (hijos con padre) · GAP-A02 (búsqueda rápida)</p>
        <p className="text-sm text-slate-500">Ordenados de mayor a menor riesgo estimado; los lotes importados salen al final con el riesgo «sin estimar». Busque por lot_id, código local, caja o contenedor.</p>
      </div>

      <div className="tarjeta grid gap-3 p-3 sm:grid-cols-2 lg:grid-cols-6">
        <form className="flex gap-2 lg:col-span-2" onSubmit={(e) => { e.preventDefault(); poner("q", buscar); }}>
          <input className="campo w-full" placeholder="Lote, código local, caja o contenedor (p. ej. PAL-OLM-1014-004)" value={buscar} onChange={(e) => setBuscar(e.target.value)} />
          <button className="btn-primario">Buscar</button>
        </form>
        <select className="campo" value={sp.get("fundo") ?? ""} onChange={(e) => poner("fundo", e.target.value)} aria-label="Fundo">
          <option value="">Todos los fundos</option>
          {["Olmos", "Pacora", "Jayanca", "Ica"].map((f) => <option key={f}>{f}</option>)}
        </select>
        <select className="campo" value={sp.get("semaforo") ?? ""} onChange={(e) => poner("semaforo", e.target.value)} aria-label="Riesgo estimado (AI-M04)">
          <option value="">Todo riesgo estimado (AI-M04)</option>
          <option value="ROJO">Rojo</option>
          <option value="AMARILLO">Amarillo</option>
          <option value="VERDE">Verde</option>
          <option value="SIN_ESTIMAR">Sin estimar</option>
        </select>
        <select className="campo" value={sp.get("tipo") ?? ""} onChange={(e) => poner("tipo", e.target.value)} aria-label="Tipo de lote">
          <option value="">Pallets</option>
          <option value="TODOS">Todos los tipos</option>
          <option value="COSECHA">Cosecha</option>
          <option value="PROCESO">Proceso</option>
        </select>
        <label className="flex items-center gap-2">
          <span className="etiqueta shrink-0">Desde</span>
          <input className="campo w-full" type="date" value={sp.get("fecha_desde") ?? ""} onChange={(e) => poner("fecha_desde", e.target.value)} />
        </label>
        <div className="flex flex-wrap items-center gap-2 sm:col-span-2 lg:col-span-6">
          <span className="etiqueta">Casos demo:</span>
          {DEMOS.map((x) => (
            <Link key={x} to={`/lotes/${x}`} className="rounded-full border border-arandano-600/30 bg-white px-3 py-1 text-xs font-semibold text-arandano-700 hover:bg-hoja-50">
              {x}
            </Link>
          ))}
        </div>
      </div>

      {error && <p className="text-rojo-fg">{error}</p>}
      {!d ? (
        <p className="text-slate-500">Cargando…</p>
      ) : d.items.length === 0 ? (
        <p className="tarjeta p-6 text-center text-slate-500">No hay lotes con esos filtros.</p>
      ) : (
        <>
          {/* Tabla en PC */}
          <div className="tarjeta hidden overflow-hidden md:block">
            <table className="w-full text-sm">
              <thead className="bg-hoja-50 text-left">
                <tr className="etiqueta">
                  <th className="px-4 py-2.5">Lote</th>
                  <th className="px-4 py-2.5">Origen → destino</th>
                  <th className="px-4 py-2.5">Etapa</th>
                  <th className="px-4 py-2.5" title="Estado decidido por STK-04, solo lectura">Estado de Calidad</th>
                  <th className="px-4 py-2.5" title="Lo calcula el modelo AI-M04; no es el estado de Calidad">Riesgo estimado (AI-M04)</th>
                  <th className="px-4 py-2.5 text-right">Prob. rechazo</th>
                  <th className="px-4 py-2.5 text-right">Merma</th>
                  <th className="px-4 py-2.5">Razón principal</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hoja-100">
                {d.items.map((l) => (
                  <tr key={l.lot_id} className="hover:bg-hoja-50">
                    <td className="px-4 py-2.5 whitespace-nowrap">
                      <Link to={`/lotes/${l.lot_id}`} className="font-semibold text-arandano-700 hover:underline" title={l.lot_id}>{l.alias_id || l.codigo_local || l.lot_id}</Link>
                      <div className="whitespace-nowrap text-xs text-slate-500">{l.tipo} · {fecha(l.fecha_hora)}</div>
                    </td>
                    <td className="px-4 py-2.5 text-xs">{l.fundo} → {(l.destino ?? "sin destino").split(",")[0]}</td>
                    <td className="px-4 py-2.5"><EtapaChip etapa={l.etapa_actual} /></td>
                    <td className="px-4 py-2.5"><EstadoCalidad c={l.estado_calidad} /></td>
                    <td className="px-4 py-2.5">
                      <div className="flex flex-wrap items-center gap-1.5">
                        {l.semaforo ? <Semaforo valor={l.semaforo} /> : <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-500" title="Lote importado o sin pallet: AI-M04 no lo estima">Sin estimar</span>}
                        {!l.dato_confiable && <span className="rounded bg-arandano-700 px-1.5 py-0.5 text-[10px] font-bold text-white">DATO NO CONFIABLE</span>}
                      </div>
                    </td>
                    <td className="px-4 py-2.5 text-right tabular-nums font-semibold">{l.prob_rechazo === null ? "—" : pct(100 * l.prob_rechazo)}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums">{l.merma_pct === null ? "—" : pct(l.merma_pct, 2)}</td>
                    <td className="px-4 py-2.5 text-slate-700">{l.razon_principal ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {/* Tarjetas en celular */}
          <div className="space-y-2 md:hidden">
            {d.items.map((l) => (
              <Link key={l.lot_id} to={`/lotes/${l.lot_id}`} className="tarjeta block p-3">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-arandano-700" title={l.lot_id}>{l.alias_id || l.codigo_local || l.lot_id}</span>
                  <EstadoCalidad c={l.estado_calidad} />
                </div>
                <div className="mt-1 flex items-center gap-2 text-xs text-slate-500">Riesgo estimado (AI-M04): {l.semaforo ? <Semaforo valor={l.semaforo} /> : "sin estimar"}</div>
                <div className="mt-1 flex items-center gap-2"><EtapaChip etapa={l.etapa_actual} /><span className="text-xs text-slate-500">{l.fundo} → {(l.destino ?? "sin destino").split(",")[0]}</span></div>
                <div className="mt-1 text-xs text-slate-500">{l.prob_rechazo === null ? "riesgo sin estimar" : `rechazo ${pct(100 * l.prob_rechazo)} · merma ${pct(l.merma_pct ?? 0, 2)}`}</div>
                <div className="mt-1 text-sm text-slate-700">{l.razon_principal ?? ""}</div>
                {!l.dato_confiable && <div className="mt-1 text-xs font-bold text-arandano-700">Dato no confiable</div>}
              </Link>
            ))}
          </div>
          <div className="flex items-center justify-between text-sm">
            <span className="text-slate-500">
              {d.total.toLocaleString("es-PE")} {d.total === 1 ? "lote" : "lotes"}{!sp.get("tipo") && !d.items.some((l) => l.tipo !== "PALLET") ? " (pallets)" : ""} · página {page} de {paginas}
              {!sp.get("tipo") && d.items.some((l) => l.tipo !== "PALLET") && " · incluye lotes de otro tipo hallados por una correspondencia (DO-07) aprobada"}
            </span>
            <div className="flex gap-2">
              <button className="btn-sec" disabled={page <= 1} onClick={() => poner("page", String(page - 1))}>Anterior</button>
              <button className="btn-sec" disabled={page >= paginas} onClick={() => poner("page", String(page + 1))}>Siguiente</button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
