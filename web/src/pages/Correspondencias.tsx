import { useEffect, useState } from "react";
import { api, fecha } from "../api";

// Fase 9 · AI-M03 sugiere hasta 3 lotes para cada código escrito a mano; la correspondencia (DO-07) solo existe si el Data Steward la aprueba.
interface Cand { lot_id: string; codigo_local: string | null; fundo: string; variedad: string; kg: number | null; fecha: string; confianza: number }
interface Item {
  id: number; codigo_local: string; fuente: string | null; fundo: string | null; variedad: string | null; fecha: string | null; kg: number | null;
  estado: "PENDIENTE" | "APROBADO" | "RECHAZADO"; resuelto_por: string | null; resuelto_en: string | null; lot_id_aprobado: string | null; confianza: number | null;
  candidatos?: Cand[]; sin_candidato_confiable?: boolean;
}
interface Resp { modelo: { version: string; umbral: number; tipo: string; aviso: string }; conteo: Record<string, number>; items: Item[] }

const COLOR = { PENDIENTE: "bg-amber-100 text-amber-800", APROBADO: "bg-green-100 text-green-800", RECHAZADO: "bg-slate-200 text-slate-700" };
const pct = (x: number) => `${(x * 100).toFixed(0)} %`;

export default function Correspondencias() {
  const [r, setR] = useState<Resp | null>(null);
  const [error, setError] = useState("");
  const [filtro, setFiltro] = useState("PENDIENTE");
  const cargar = () => api<Resp>("/correspondencias").then(setR).catch((e) => setError((e as Error).message));
  useEffect(() => { cargar(); }, []);

  async function decidir(id: number, ruta: string, cuerpo?: object) {
    setError("");
    try {
      await api(`/correspondencias/${id}/${ruta}`, { method: "POST", body: cuerpo ? JSON.stringify(cuerpo) : undefined });
      await cargar();
    } catch (e) { setError((e as Error).message); }
  }

  if (!r) return error ? <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p> : <p className="text-sm text-slate-500">Cargando…</p>;
  const filas = r.items.filter((i) => !filtro || i.estado === filtro);
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-tinta">Correspondencias de códigos locales</h1>
        <p className="text-sm text-slate-500">Brechas que atiende: GAP-B01 (identidad del lote) · GAP-D01 (identidad y genealogía) · GAP-D03 (gobierno del dato)</p>
      </div>
      <p className="rounded-lg bg-hoja-50 px-3 py-2 text-sm text-slate-700">
        <strong>AI-M03 solo sugiere.</strong> Es {r.modelo.tipo} ({r.modelo.version}); propone hasta 3 lotes de cosecha por código y solo muestra los de confianza ≥ {pct(r.modelo.umbral)}.
        La correspondencia (DO-07) existe únicamente si usted aprueba una candidata; queda su usuario y la hora. Aprobar no cambia el estado de Calidad de ningún lote.
      </p>
      {error && <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>}

      <div className="flex flex-wrap gap-2 text-sm">
        {(["PENDIENTE", "APROBADO", "RECHAZADO", ""] as const).map((e) => (
          <button key={e || "t"} className={`rounded-full px-3 py-1 font-semibold ${filtro === e ? "bg-tinta text-white" : "bg-slate-100"}`} onClick={() => setFiltro(e)}>
            {e ? `${e.toLowerCase()} (${r.conteo[e] ?? 0})` : "todos"}
          </button>
        ))}
      </div>

      {filas.length === 0 && <p className="text-sm text-slate-500">No hay códigos en este estado.</p>}
      {filas.map((i) => (
        <div key={i.id} className="tarjeta space-y-3 p-4">
          <div className="flex flex-wrap items-center gap-3">
            <span className="font-mono text-lg font-bold text-tinta">{i.codigo_local}</span>
            <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${COLOR[i.estado]}`}>{i.estado.toLowerCase()}</span>
            <span className="text-xs text-slate-500">{[i.fuente, i.fundo, i.variedad, i.fecha, i.kg != null ? `${i.kg} kg` : null].filter(Boolean).join(" · ")}</span>
          </div>
          {i.estado === "PENDIENTE" && (
            <>
              {i.sin_candidato_confiable ? (
                <p className="rounded-lg bg-slate-50 px-3 py-2 text-sm font-semibold text-slate-700">Sin candidato confiable (ninguno llega a {pct(r.modelo.umbral)}). Puede marcarlo como «Ninguno».</p>
              ) : (
                <ol className="space-y-2">
                  {i.candidatos!.map((c, n) => (
                    <li key={c.lot_id} className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 px-3 py-2 text-sm">
                      <span className="font-bold">#{n + 1}</span>
                      <span className="font-mono">{c.codigo_local}</span>
                      <span className="text-xs text-slate-500">{c.lot_id} · {c.fundo} · {c.variedad} · {c.kg} kg · {c.fecha}</span>
                      <span className="ml-auto font-semibold">{pct(c.confianza)}</span>
                      <button className="btn-primario" onClick={() => decidir(i.id, "aprobar", { lot_id: c.lot_id })}>Aprobar #{n + 1}</button>
                    </li>
                  ))}
                </ol>
              )}
              <button className="btn-sec" onClick={() => decidir(i.id, "ninguno")}>Ninguno</button>
            </>
          )}
          {i.estado === "APROBADO" && <p className="text-sm text-slate-700">Aprobado → <span className="font-mono">{i.lot_id_aprobado}</span> (confianza {i.confianza != null ? pct(i.confianza) : "—"}) por {i.resuelto_por} · {i.resuelto_en ? fecha(i.resuelto_en) : ""}</p>}
          {i.estado === "RECHAZADO" && <p className="text-sm text-slate-700">Ninguna candidata: decidido por {i.resuelto_por} · {i.resuelto_en ? fecha(i.resuelto_en) : ""}. No se creó correspondencia.</p>}
        </div>
      ))}
    </div>
  );
}
