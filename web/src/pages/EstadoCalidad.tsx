import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, fecha, etiqueta } from "../api";
import { EstadoCalidad, nombreOrigen } from "../components/EstadoCalidad";
import { EtapaChip } from "../components/Etapas";

// Fase 4 · GAP-D02 (linaje) y GAP-D03 (gobierno): estado de Calidad EFECTIVO con HOLD heredado. Solo lectura (PR-06).
interface Item {
  lot_id: string; alias_id: string | null; codigo_local: string | null; tipo: string; fundo: string; etapa_actual: string;
  estado: string; heredado: boolean; hereda_de: { lot_id: string; alias_id: string | null; codigo_local: string | null } | null;
  qa_id: string | null; decidido_por: string | null; decidido_en: string | null; explicacion: string;
  decisiones_sin_autoridad: { qa_id: string; estado: string; decidido_por: string | null }[];
}
interface Resp { total: number; conteo: Record<string, number>; items: Item[] }

const FILTROS: [string, string, string][] = [["", "", "Todos"], ["HOLD", "false", "HOLD propio"], ["HOLD", "true", "HOLD heredado"],
  ["LIBERADO", "", "Liberados"], ["RECHAZADO", "", "Rechazados"]];

export default function EstadoCalidadPagina() {
  const [f, setF] = useState(2);
  const [d, setD] = useState<Resp | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const [estado, heredado] = FILTROS[f];
    const q = new URLSearchParams({ size: "100" });
    if (estado) q.set("estado", estado);
    if (heredado) q.set("heredado", heredado);
    setError("");
    api<Resp>(`/calidad/estados?${q}`).then(setD).catch((e) => setError((e as Error).message));
  }, [f]);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-tinta">Estado de Calidad</h1>
        <p className="text-sm text-slate-500">Brechas que atiende: GAP-D02 (linaje) · GAP-D03 (gobierno del dato)</p>
      </div>
      <p className="rounded-lg bg-hoja-50 px-3 py-2 text-sm text-slate-700">
        Solo lectura: el estado lo decide Calidad (STK-04) fuera de esta app. Un lote cuyo ancestro está en <strong>HOLD</strong> sigue en HOLD (heredado)
        hasta que STK-04 decida sobre él; una liberación de otro rol no lo libera. El riesgo estimado por el modelo (AI-M04) es otra cosa y no cambia este estado.
      </p>
      {d && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          {([["HOLD propio", d.conteo.HOLD], ["HOLD heredado", d.conteo.HOLD_HEREDADO], ["Liberados", d.conteo.LIBERADO], ["Rechazados", d.conteo.RECHAZADO], ["Pendientes con decisión", d.conteo.PENDIENTE]] as [string, number][]).map(([t, v]) => (
            <div key={t} className="rounded-lg border border-hoja-100 p-3"><div className="etiqueta">{t}</div><div className="text-2xl font-black text-tinta">{v}</div></div>
          ))}
        </div>
      )}
      <div className="flex flex-wrap gap-2">
        {FILTROS.map(([, , t], i) => (
          <button key={t} className={i === f ? "btn-primario" : "btn-sec"} onClick={() => setF(i)}>{t}</button>
        ))}
      </div>
      {error && <p className="rounded-lg bg-rojo-bg px-3 py-2 text-sm text-rojo-fg">{error}</p>}
      {d && (
        <div className="tarjeta overflow-x-auto p-4">
          <table className="w-full min-w-[760px] text-sm">
            <thead className="bg-hoja-50 text-left"><tr className="etiqueta">
              <th className="px-3 py-2">Lote</th><th className="px-3 py-2">Tipo</th><th className="px-3 py-2">Etapa</th>
              <th className="px-3 py-2">Estado de Calidad</th><th className="px-3 py-2">Por qué</th></tr></thead>
            <tbody className="divide-y divide-hoja-100">
              {d.items.map((l) => (
                <tr key={l.lot_id}>
                  <td className="px-3 py-2"><Link to={`/lotes/${l.lot_id}`} className="font-semibold text-arandano-700 hover:underline" title={l.lot_id}>{l.codigo_local || etiqueta(l)}</Link>
                    <div className="text-xs text-slate-500">{l.fundo}</div></td>
                  <td className="px-3 py-2 text-xs">{l.tipo}</td><td className="px-3 py-2"><EtapaChip etapa={l.etapa_actual} /></td>
                  <td className="px-3 py-2"><EstadoCalidad c={l} /></td>
                  <td className="px-3 py-2 text-xs text-slate-700">{l.explicacion}
                    {l.hereda_de && <> Origen: <Link className="underline" to={`/lotes/${l.hereda_de.lot_id}`}>{nombreOrigen(l.hereda_de)}</Link>.</>}
                    {l.decisiones_sin_autoridad.map((x) => <div key={x.qa_id} className="text-ambar-fg">{x.qa_id} ({x.estado}) por «{x.decidido_por ?? "sin aprobador"}» no cuenta: solo STK-04 decide.</div>)}
                    {l.decidido_en && <div className="text-slate-400">{fecha(l.decidido_en)}</div>}</td>
                </tr>
              ))}
              {!d.items.length && <tr><td colSpan={5} className="px-3 py-6 text-center text-slate-500">Sin lotes en este filtro. Importe la captura diaria para ver estados de Calidad.</td></tr>}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
