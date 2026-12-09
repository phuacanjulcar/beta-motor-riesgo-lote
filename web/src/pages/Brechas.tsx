import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";

// Fase 8 · las 19 brechas del Gap Register (docs/gap_register.csv). IDs, nombres y decisión vienen del register sin cambios;
// el estado (atendida / con hallazgos / fuera del alcance) es una columna propia de la app. Solo lectura.
interface Indicador { nombre: string; valor: number | string; unidad: string; meta: string; cumple: boolean | null; detalle: string }
interface Gap {
  id: string; nombre: string; prioridad: string; decision: string; candidato_crc: string; unidad_que_se_compara: string;
  estado_app: string; motivo: string | null; indicador: Indicador | null; pantallas: { ruta: string; nombre: string }[];
}
interface Sm { id: string; nombre: string; valor: number; unidad: string; meta: string; cumple: boolean; detalle?: string; promedio_ms?: number; muestra?: number; origen?: string }
interface Resp {
  total: number; conteo: Record<string, number>; items: Gap[]; alcance_indicadores: string;
  indicadores: { "SM-01": Sm; "SM-02": { importados: Sm | null; sinteticos: Sm }; "SM-03": { importados: Sm | null; sinteticos: Sm }; "SM-06": Sm };
}

const COLOR: Record<string, string> = {
  atendida: "bg-green-100 text-green-800",
  "con hallazgos": "bg-amber-100 text-amber-800",
  "fuera del alcance": "bg-slate-200 text-slate-700",
  "sin datos": "bg-slate-100 text-slate-500",
};
const num = (v: number | string) => (typeof v === "number" ? v.toLocaleString("es-PE") : v);

function Tarjeta({ t, s }: { t: string; s?: Sm | null }) {
  if (!s) return <div className="tarjeta p-3"><div className="etiqueta">{t}</div><div className="text-sm text-slate-500">Sin datos importados</div></div>;
  return (
    <div className="tarjeta p-3">
      <div className="etiqueta">{t}</div>
      <div className="text-2xl font-bold text-tinta">{num(s.valor)} <span className="text-sm font-normal text-slate-500">{s.unidad}</span></div>
      <div className={`text-xs font-semibold ${s.cumple ? "text-green-700" : "text-amber-700"}`}>Meta {s.meta} · {s.cumple ? "cumple" : "no cumple"}</div>
      {s.id === "SM-01" && <div className="text-xs text-slate-500">Tiempo real medido sobre {s.muestra} lotes ({s.origen}); promedio {s.promedio_ms} ms.</div>}
    </div>
  );
}

export default function Brechas() {
  const [r, setR] = useState<Resp | null>(null);
  const [error, setError] = useState("");
  const [filtro, setFiltro] = useState("");
  useEffect(() => { api<Resp>("/brechas").then(setR).catch((e) => setError((e as Error).message)); }, []);
  if (error) return <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>;
  if (!r) return <p className="text-sm text-slate-500">Cargando…</p>;
  const filas = filtro ? r.items.filter((g) => g.estado_app === filtro) : r.items;
  const i = r.indicadores;
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-tinta">Brechas</h1>
        <p className="text-sm text-slate-500">Brechas que atiende: las {r.total} del Gap Register (GAP-B01 … GAP-T08). Cada indicador se calcula con los datos cargados ({r.alcance_indicadores}).</p>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Tarjeta t="SM-01 · historial de un lote" s={i["SM-01"]} />
        <Tarjeta t="SM-02 · pallets con E1–E7" s={i["SM-02"].importados ?? i["SM-02"].sinteticos} />
        <Tarjeta t="SM-03 · hijos sin padre" s={i["SM-03"].importados ?? i["SM-03"].sinteticos} />
        <Tarjeta t="SM-06 · mermas con etapa y tipo" s={i["SM-06"]} />
      </div>

      <div className="flex flex-wrap gap-2 text-sm">
        <button className={`rounded-full px-3 py-1 font-semibold ${filtro === "" ? "bg-tinta text-white" : "bg-slate-100"}`} onClick={() => setFiltro("")}>Todas ({r.total})</button>
        {Object.entries(r.conteo).map(([k, v]) => (
          <button key={k} className={`rounded-full px-3 py-1 font-semibold ${COLOR[k]} ${filtro === k ? "ring-2 ring-tinta" : ""}`} onClick={() => setFiltro(filtro === k ? "" : k)}>{k} ({v})</button>
        ))}
      </div>

      <div className="tarjeta overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-hoja-100 text-xs uppercase text-slate-500">
            <tr><th className="p-2">ID</th><th className="p-2">Brecha</th><th className="p-2">Decisión del register</th><th className="p-2">Estado (app)</th><th className="p-2">Indicador</th><th className="p-2">Pantalla</th></tr>
          </thead>
          <tbody>
            {filas.map((g) => (
              <tr key={g.id} className="border-b border-slate-100 align-top">
                <td className="whitespace-nowrap p-2 font-mono font-semibold">{g.id}</td>
                <td className="p-2"><div className="font-semibold text-tinta">{g.nombre}</div><div className="text-xs text-slate-500">Prioridad {g.prioridad} · {g.candidato_crc}</div></td>
                <td className="max-w-[16rem] p-2 text-xs text-slate-600">{g.decision}</td>
                <td className="p-2"><span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${COLOR[g.estado_app] ?? ""}`}>{g.estado_app}</span></td>
                <td className="p-2 text-xs">
                  {g.indicador ? (
                    <>
                      <div className="font-semibold text-slate-700">{g.indicador.nombre}</div>
                      <div>{num(g.indicador.valor)} {g.indicador.unidad} · meta {g.indicador.meta}</div>
                      <div className="text-slate-500">{g.indicador.detalle}</div>
                    </>
                  ) : <span className="text-slate-600">{g.motivo}</span>}
                </td>
                <td className="p-2 text-xs">
                  {g.pantallas.length ? g.pantallas.map((p) => <div key={p.ruta}><Link className="text-arandano-700 hover:underline" to={p.ruta}>{p.nombre}</Link></div>) : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-slate-500">
        «Con hallazgos» no es un fallo del sistema: indica que los datos cargados incumplen el indicador (en el archivo de ejemplo hay fallas puestas a propósito).
        «Fuera del alcance» es infraestructura (GAP-A03, T02, T03, T05, T07) o decisión del Board (GAP-B03).
        «Atendida» no significa cerrada: una brecha solo la cierra el Board con datos reales.
      </p>
    </div>
  );
}
