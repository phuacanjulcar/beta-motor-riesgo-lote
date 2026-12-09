import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, fecha, pct, etiqueta } from "../api";
import Semaforo from "../components/Semaforo";
import { ETAPAS } from "../components/Etapas";

interface Resumen { total: number; etapas: { etapa: string; nombre: string; total: number }[] }
interface Item {
  lot_id: string; alias_id: string | null; tipo: string; fundo: string; origen: string; destino: string; ultimo_evento: string | null;
  semaforo: string | null; prob_rechazo: number | null;
}
interface Pagina { etapa: string; nombre: string; total: number; page: number; size: number; items: Item[] }

const TIPO: Record<string, string> = { COSECHA: "Cosecha", PROCESO: "Proceso", PALLET: "Pallet" };

export default function MapaEtapas() {
  const [sp, setSp] = useSearchParams();
  const etapa = sp.get("etapa") ?? "E6";
  const fundo = sp.get("fundo") ?? "";
  const page = Number(sp.get("page") ?? 1);
  const [r, setR] = useState<Resumen | null>(null);
  const [lista, setLista] = useState<Pagina | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Resumen>(`/etapas${fundo ? `?fundo=${fundo}` : ""}`).then(setR).catch((e) => setError(e.message));
  }, [fundo]);
  useEffect(() => {
    setLista(null);
    const q = new URLSearchParams({ page: String(page), size: "15", ...(fundo ? { fundo } : {}) });
    api<Pagina>(`/etapas/${etapa}/lotes?${q}`).then(setLista).catch((e) => setError(e.message));
  }, [etapa, fundo, page]);

  const poner = (cambios: Record<string, string>) => {
    const p = new URLSearchParams(sp);
    Object.entries(cambios).forEach(([k, v]) => (v ? p.set(k, v) : p.delete(k)));
    if (!("page" in cambios)) p.delete("page");
    setSp(p);
  };
  const paginas = lista ? Math.max(1, Math.ceil(lista.total / lista.size)) : 1;
  const enCurso = r ? r.etapas.filter((e) => e.etapa !== "E7").reduce((a, e) => a + e.total, 0) : 0;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-tinta">Mapa de etapas</h1>
          <p className="text-sm text-slate-500">Brechas que atiende: GAP-B02 (etapas E1–E7)</p>
          <p className="text-sm text-slate-500">
            Dónde está hoy cada lote. {r && <>{r.total.toLocaleString("es-PE")} lotes en total · <strong>{enCurso}</strong> en curso.</>} Seleccione una etapa para ver sus lotes.
          </p>
        </div>
        <label className="flex items-center gap-2">
          <span className="etiqueta">Fundo</span>
          <select className="campo" value={fundo} onChange={(e) => poner({ fundo: e.target.value })}>
            <option value="">Todos</option>
            {["Olmos", "Pacora", "Jayanca", "Ica"].map((f) => <option key={f}>{f}</option>)}
          </select>
        </label>
      </div>
      {error && <p className="text-rojo-fg">{error}</p>}

      {/* Flujo E1 → E7: cada tarjeta es un botón de filtro */}
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7" role="tablist" aria-label="Etapas">
        {ETAPAS.map((e, i) => {
          const total = r?.etapas.find((x) => x.etapa === e.etapa)?.total;
          const activa = e.etapa === etapa;
          return (
            <button
              key={e.etapa}
              role="tab"
              aria-selected={activa}
              onClick={() => poner({ etapa: e.etapa })}
              className={`relative rounded-xl border-2 p-3 text-left transition ${
                activa ? "border-arandano-700 bg-white shadow-md" : "border-hoja-100 bg-white hover:border-hoja-600"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className={`grid h-7 w-7 place-items-center rounded-full text-xs font-bold ${activa ? "bg-arandano-700 text-white" : "bg-hoja-100 text-hoja-800"}`}>
                  {e.etapa}
                </span>
                {i < ETAPAS.length - 1 && <span className="hidden text-slate-300 lg:inline" aria-hidden>→</span>}
              </div>
              <div className="mt-2 text-2xl font-black tabular-nums text-tinta">{total ?? "…"}</div>
              <div className="text-xs font-semibold leading-tight text-slate-600">{e.nombre}</div>
            </button>
          );
        })}
      </div>

      <div className="tarjeta overflow-hidden">
        <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-hoja-100 px-4 py-3">
          <h2 className="font-bold text-tinta">
            {etapa} · {ETAPAS.find((e) => e.etapa === etapa)?.nombre}
            {lista && <span className="ml-2 text-sm font-normal text-slate-500">{lista.total.toLocaleString("es-PE")} lotes</span>}
          </h2>
          {etapa === "E7" && <span className="text-xs text-slate-500">Lotes ya despachados (más recientes primero)</span>}
        </div>
        {!lista ? (
          <p className="p-4 text-slate-500">Cargando…</p>
        ) : lista.items.length === 0 ? (
          <p className="p-6 text-center text-slate-500">No hay lotes en esta etapa{fundo ? ` para el fundo ${fundo}` : ""}.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-sm">
              <thead className="bg-hoja-50 text-left">
                <tr className="etiqueta">
                  <th className="px-4 py-2">Lote</th>
                  <th className="px-4 py-2">Tipo</th>
                  <th className="px-4 py-2">Origen → destino</th>
                  <th className="px-4 py-2">Llegó a la etapa</th>
                  <th className="px-4 py-2" title="Lo calcula AI-M04; no es el estado de Calidad">Riesgo estimado (AI-M04)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hoja-100">
                {lista.items.map((l) => (
                  <tr key={l.lot_id} className="hover:bg-hoja-50">
                    <td className="whitespace-nowrap px-4 py-2">
                      <Link to={`/lotes/${l.lot_id}`} className="font-semibold text-arandano-700 hover:underline" title={l.lot_id}>{etiqueta(l)}</Link>
                    </td>
                    <td className="px-4 py-2">{TIPO[l.tipo] ?? l.tipo}</td>
                    <td className="px-4 py-2 text-slate-700">{l.origen} → {l.destino ?? "sin destino"}</td>
                    <td className="whitespace-nowrap px-4 py-2 text-slate-500">{l.ultimo_evento ? fecha(l.ultimo_evento) : "—"}</td>
                    <td className="px-4 py-2">
                      {l.semaforo ? (
                        <span className="flex items-center gap-2"><Semaforo valor={l.semaforo} /><span className="tabular-nums text-xs">{pct(100 * (l.prob_rechazo ?? 0))}</span></span>
                      ) : (
                        <span className="text-xs text-slate-400">Se calcula al paletizar</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {lista && paginas > 1 && (
          <div className="flex items-center justify-between border-t border-hoja-100 px-4 py-2 text-sm">
            <span className="text-slate-500">Página {page} de {paginas}</span>
            <div className="flex gap-2">
              <button className="btn-sec" disabled={page <= 1} onClick={() => poner({ page: String(page - 1) })}>Anterior</button>
              <button className="btn-sec" disabled={page >= paginas} onClick={() => poner({ page: String(page + 1) })}>Siguiente</button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
