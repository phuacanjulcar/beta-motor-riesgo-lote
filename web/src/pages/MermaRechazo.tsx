import { useEffect, useState } from "react";
import { api } from "../api";

// Fase 8 · KPI de merma y rechazo con una sola fórmula (GAP-B05). Solo lectura, sobre datos importados.
interface Kpi {
  alcance: string; formulas: Record<string, string>; kg_cosechados: number; merma_kg: number; pct_merma: number; rechazo_kg: number; pct_rechazo: number;
  lotes_rechazados: string[]; por_etapa: { etapa: string; merma_kg: number; pct: number }[]; por_tipo: { tipo: string; merma_kg: number; pct: number }[];
  merma_sin_tipo_kg: number; matriz: Record<string, Record<string, number>>;
  por_fundo: { fundo: string; kg_cosechados: number; merma_kg: number; pct_merma: number; rechazo_kg: number; pct_rechazo: number }[];
  estimado: { rotulo: string; detalle: string };
}
const n = (v: number, d = 2) => v.toLocaleString("es-PE", { maximumFractionDigits: d });

export default function MermaRechazo() {
  const [k, setK] = useState<Kpi | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { api<Kpi>("/kpi/merma").then(setK).catch((e) => setError((e as Error).message)); }, []);
  if (error) return <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>;
  if (!k) return <p className="text-sm text-slate-500">Cargando…</p>;
  const tipos = k.por_tipo.map((t) => t.tipo);
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-tinta">Merma y rechazo</h1>
        <p className="text-sm text-slate-500">Brechas que atiende: GAP-B05 (merma con etapa y tipo) · GAP-B02 (atribución por linaje)</p>
      </div>
      <p className="rounded-lg bg-hoja-50 px-3 py-2 text-sm text-slate-700">
        <strong>Medido:</strong> {k.alcance} · <strong>{k.formulas.merma}</strong> · <strong>{k.formulas.rechazo}</strong>. Atribución a fundos: {k.formulas.atribucion.toLowerCase()}.
      </p>

      <div className="grid gap-3 sm:grid-cols-3">
        <div className="tarjeta p-3"><div className="etiqueta">Kg cosechados</div><div className="text-2xl font-bold">{n(k.kg_cosechados, 0)} kg</div></div>
        <div className="tarjeta p-3"><div className="etiqueta">% merma</div><div className="text-2xl font-bold">{n(k.pct_merma)} %</div><div className="text-xs text-slate-500">{n(k.merma_kg)} kg de merma</div></div>
        <div className="tarjeta p-3"><div className="etiqueta">% rechazo</div><div className="text-2xl font-bold">{n(k.pct_rechazo)} %</div><div className="text-xs text-slate-500">{n(k.rechazo_kg)} kg RECHAZADO{k.lotes_rechazados.length ? ` · ${k.lotes_rechazados.join(", ")}` : ""}</div></div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="tarjeta overflow-x-auto p-3">
          <h2 className="font-bold text-tinta">Por etapa (E1–E7) y tipo (M1–M4)</h2>
          <table className="mt-2 w-full text-left text-sm">
            <thead className="text-xs uppercase text-slate-500"><tr><th className="p-1">Etapa</th>{tipos.map((t) => <th key={t} className="p-1 text-right">{t}</th>)}<th className="p-1 text-right">Total kg</th><th className="p-1 text-right">%</th></tr></thead>
            <tbody>
              {k.por_etapa.map((e) => (
                <tr key={e.etapa} className="border-t border-slate-100">
                  <td className="p-1 font-semibold">{e.etapa}</td>
                  {tipos.map((t) => <td key={t} className="p-1 text-right">{n(k.matriz[e.etapa]?.[t] ?? 0)}</td>)}
                  <td className="p-1 text-right font-semibold">{n(e.merma_kg)}</td><td className="p-1 text-right">{n(e.pct)}</td>
                </tr>
              ))}
              <tr className="border-t-2 border-slate-300 font-bold">
                <td className="p-1">Total</td>{k.por_tipo.map((t) => <td key={t.tipo} className="p-1 text-right">{n(t.merma_kg)}</td>)}<td className="p-1 text-right">{n(k.merma_kg)}</td><td className="p-1 text-right">{n(k.pct_merma)}</td>
              </tr>
            </tbody>
          </table>
          {k.merma_sin_tipo_kg > 0 && <p className="mt-1 text-xs text-amber-700">{n(k.merma_sin_tipo_kg)} kg sin tipo válido.</p>}
          <p className="mt-2 text-xs text-slate-500">Solo se muestran los códigos M1–M4: sus nombres no están definidos en las fuentes del proyecto.</p>
        </div>

        <div className="tarjeta overflow-x-auto p-3">
          <h2 className="font-bold text-tinta">Por fundo (según el kg aportado en la genealogía)</h2>
          <table className="mt-2 w-full text-left text-sm">
            <thead className="text-xs uppercase text-slate-500"><tr><th className="p-1">Fundo</th><th className="p-1 text-right">Kg cosechados</th><th className="p-1 text-right">Merma kg</th><th className="p-1 text-right">% merma</th><th className="p-1 text-right">Rechazo kg</th><th className="p-1 text-right">% rechazo</th></tr></thead>
            <tbody>
              {k.por_fundo.map((f) => (
                <tr key={f.fundo} className="border-t border-slate-100">
                  <td className="p-1 font-semibold">{f.fundo}</td><td className="p-1 text-right">{n(f.kg_cosechados, 0)}</td><td className="p-1 text-right">{n(f.merma_kg)}</td>
                  <td className="p-1 text-right">{n(f.pct_merma)}</td><td className="p-1 text-right">{n(f.rechazo_kg)}</td><td className="p-1 text-right">{n(f.pct_rechazo)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-xs text-slate-500">Un lote sin padre queda como «sin origen (huérfano)»: no se le inventa fundo.</p>
        </div>
      </div>

      <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
        <strong>{k.estimado.rotulo}:</strong> {k.estimado.detalle}
      </p>
    </div>
  );
}
