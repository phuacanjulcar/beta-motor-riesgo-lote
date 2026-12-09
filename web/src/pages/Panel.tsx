import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Legend, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, pct, Sesion } from "../api";
import AvisoSintetico from "../components/AvisoSintetico";
import DondeSePierde, { MermaEtapa, MermaFundo } from "../components/DondeSePierde";

interface Fundo { fundo: string; verde: number; amarillo: number; rojo: number; rechazo_estimado_pct: number; merma_pct: number }
interface PanelData {
  total_pallets: number; n_verde: number; n_amarillo: number; n_rojo: number; pct_riesgo: number; pct_rojo: number;
  rechazo_estimado_pct: number; merma_estimada_pct: number; meta_rechazo_pct: number; linea_base_pct: [number, number];
  alertas_abiertas: number; alertas_dato_abiertas: number; por_fundo: Fundo[];
  merma_por_etapa: MermaEtapa[]; merma_por_etapa_fundo: MermaFundo[];
}

function Kpi({ titulo, valor, detalle, tono = "" }: { titulo: string; valor: string; detalle: string; tono?: string }) {
  return (
    <div className="tarjeta p-4">
      <div className="etiqueta">{titulo}</div>
      <div className={`mt-1 text-3xl font-black tabular-nums ${tono || "text-tinta"}`}>{valor}</div>
      <div className="mt-1 text-xs text-slate-500">{detalle}</div>
    </div>
  );
}

export default function Panel({ sesion }: { sesion: Sesion }) {
  const [d, setD] = useState<PanelData | null>(null);
  const [error, setError] = useState("");
  const [recalculando, setRecalculando] = useState(false);
  const [aviso, setAviso] = useState("");

  const cargar = () => api<PanelData>("/panel").then(setD).catch((e) => setError(e.message));
  useEffect(() => {
    cargar();
  }, []);

  async function recalcular() {
    setRecalculando(true);
    setAviso("");
    try {
      await api("/modelo/recalcular", { method: "POST" });
      await cargar();
      setAviso(`Modelo reentrenado y predicciones actualizadas a las ${new Date().toLocaleTimeString("es-PE")}.`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setRecalculando(false);
    }
  }

  if (error) return <p className="text-rojo-fg">{error}</p>;
  if (!d) return <p className="text-slate-500">Cargando panel…</p>;
  const cumple = d.rechazo_estimado_pct <= d.meta_rechazo_pct;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-tinta">Panel de gerencia</h1>
          <p className="text-sm text-slate-500">{d.total_pallets.toLocaleString("es-PE")} pallets evaluados</p>
          <p className="text-sm text-slate-500">Brechas que atiende: GAP-B05 (merma por etapa y tipo; ver «Merma y rechazo» con datos importados)</p>
        </div>
        {sesion.rol === "gerencia" && (
          <div className="text-right">
            <button className="btn-primario" onClick={recalcular} disabled={recalculando}>
              {recalculando ? "Recalculando… (≈20 s)" : "Recalcular"}
            </button>
            <p className="mt-1 text-xs text-slate-500" role="status">{recalculando ? "Reentrenando modelos y recalculando todos los pallets." : aviso}</p>
          </div>
        )}
      </div>
      <AvisoSintetico />

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Kpi titulo="Pallets en riesgo" valor={pct(d.pct_riesgo)} tono="text-ambar-fg"
          detalle={`${d.n_rojo} en rojo y ${d.n_amarillo} en amarillo`} />
        <Kpi titulo="Rechazo estimado" valor={pct(d.rechazo_estimado_pct)} tono={cumple ? "text-verde-fg" : "text-rojo-fg"}
          detalle={`Meta ≤ ${pct(d.meta_rechazo_pct, 0)} · ${cumple ? "cumple" : "no cumple"} · línea base ${d.linea_base_pct[0]}–${d.linea_base_pct[1]} %`} />
        <Kpi titulo="Merma estimada" valor={pct(d.merma_estimada_pct, 2)} detalle="Estimado [DE] · promedio por pallet (≈0,3 % por hora sin frío)" />
        <Link to="/alertas" className="block rounded-xl transition hover:-translate-y-0.5 hover:shadow-md">
          <Kpi titulo="Alertas abiertas" valor={String(d.alertas_abiertas)} tono="text-arandano-700"
            detalle={`${d.alertas_dato_abiertas} por dato no confiable · ver bandeja →`} />
        </Link>
      </div>

      <div className="tarjeta p-4">
        <h2 className="font-bold text-tinta">Rechazo estimado frente a la meta</h2>
        <p className="mb-3 text-xs text-slate-500">Barra: estimado actual. Línea verde: meta de 2 %. Zona gris: línea base estimada (3 % a 6 %).</p>
        <div className="relative h-8 overflow-hidden rounded-full bg-hoja-50">
          <div className="absolute inset-y-0 bg-slate-200" style={{ left: `${(3 / 8) * 100}%`, width: `${(3 / 8) * 100}%` }} />
          <div className={`absolute inset-y-1 left-0 rounded-full ${cumple ? "bg-verde-dot" : "bg-rojo-dot"}`}
            style={{ width: `${Math.min(d.rechazo_estimado_pct / 8, 1) * 100}%` }} />
          <div className="absolute inset-y-0 w-0.5 bg-hoja-800" style={{ left: `${(2 / 8) * 100}%` }} />
        </div>
        <div className="mt-1 flex justify-between text-[11px] text-slate-500"><span>0 %</span><span>2 % meta</span><span>4 %</span><span>6 %</span><span>8 %</span></div>
      </div>

      <DondeSePierde etapas={d.merma_por_etapa} porFundo={d.merma_por_etapa_fundo} />

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="tarjeta p-4">
          <h2 className="font-bold text-tinta">Pallets por riesgo estimado (AI-M04) y fundo</h2>
          <div className="mt-3 h-64">
            <ResponsiveContainer>
              <BarChart data={d.por_fundo} margin={{ left: -10 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#dfeae2" />
                <XAxis dataKey="fundo" tick={{ fontSize: 12 }} />
                <YAxis tick={{ fontSize: 12 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="verde" name="Verde" stackId="s" fill="#22a053" />
                <Bar dataKey="amarillo" name="Amarillo" stackId="s" fill="#e0a100" />
                <Bar dataKey="rojo" name="Rojo" stackId="s" fill="#d63a2f" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="tarjeta p-4">
          <h2 className="font-bold text-tinta">Rechazo estimado por fundo (%)</h2>
          <div className="mt-3 h-64">
            <ResponsiveContainer>
              <BarChart data={d.por_fundo} margin={{ left: -10 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#dfeae2" />
                <XAxis dataKey="fundo" tick={{ fontSize: 12 }} />
                <YAxis tick={{ fontSize: 12 }} />
                <Tooltip formatter={(v: number) => pct(v, 2)} />
                <ReferenceLine y={2} stroke="#245638" strokeDasharray="4 4" label={{ value: "Meta 2 %", fontSize: 11, position: "insideTopRight" }} />
                <Bar dataKey="rechazo_estimado_pct" name="Rechazo estimado" fill="#3c3f8f" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
}
