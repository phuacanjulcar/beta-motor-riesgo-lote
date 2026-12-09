import { useEffect, useState } from "react";
import { api, fecha, leerSesion } from "../api";

// Fase 3 · GAP-D02 (evento y linaje) y GAP-D03 (gobierno del dato): reglas DQ-01..DQ-07 y GR-07 sobre lo importado. Solo lectura.
interface Regla { regla: string; objeto: string; texto: string; estado: "CUMPLE" | "CON_HALLAZGOS" | "SIN_DATOS"; hallazgos: number; afectados: number }
interface Hallazgo {
  regla: string; objeto: string; hoja: string; fila: number | null; fila_hasta: number | null; cantidad: number;
  referencia: string; detalle: string; estado: string;
}
interface Resumen { alcance: { import_id: string | null; importaciones: number; lotes: number; filas: number }; reglas: Regla[]; total_hallazgos: number }
interface Previa { import_id: string; archivo: string; importado_en: string }

const BASE = import.meta.env.VITE_API_URL || "/api";
const filaTxt = (h: Hallazgo) => (h.fila == null ? "—" : h.fila_hasta ? `${h.fila}–${h.fila_hasta}` : `${h.fila}`);

export default function CalidadDato() {
  const [importId, setImportId] = useState("");
  const [previas, setPrevias] = useState<Previa[]>([]);
  const [res, setRes] = useState<Resumen | null>(null);
  const [hall, setHall] = useState<Hallazgo[]>([]);
  const [filtro, setFiltro] = useState("");
  const [error, setError] = useState("");

  useEffect(() => { api<{ items: Previa[] }>("/import").then((d) => setPrevias(d.items)).catch(() => undefined); }, []);
  useEffect(() => {
    const q = importId ? `?import_id=${importId}` : "";
    setError("");
    api<Resumen>(`/dq${q}`).then(setRes).catch((e) => setError((e as Error).message));
    api<{ items: Hallazgo[] }>(`/dq/hallazgos${q}${q ? "&" : "?"}size=500`).then((d) => setHall(d.items)).catch(() => undefined);
  }, [importId]);

  async function exportar() {
    const r = await fetch(`${BASE}/dq/export.csv${importId ? `?import_id=${importId}` : ""}`, { headers: { Authorization: `Bearer ${leerSesion()?.token}` } });
    if (!r.ok) return setError("No se pudo exportar el CSV");
    const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(await r.blob()), download: "calidad_del_dato.csv" });
    a.click();
    URL.revokeObjectURL(a.href);
  }

  const visibles = filtro ? hall.filter((h) => h.regla === filtro) : hall;
  const pill = (r: Regla) =>
    r.estado === "CUMPLE" ? <span className="rounded-full bg-hoja-50 px-2 py-0.5 text-xs font-semibold text-hoja-800">Cumple</span>
    : r.estado === "SIN_DATOS" ? <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-500">Sin datos</span>
    : <span className="rounded-full bg-ambar-bg px-2 py-0.5 text-xs font-semibold text-ambar-fg">{r.hallazgos} {r.hallazgos === 1 ? "hallazgo" : "hallazgos"}</span>;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-tinta">Calidad del dato</h1>
        <p className="text-sm text-slate-500">Brechas que atiende: GAP-D02 (evento y linaje) · GAP-D03 (gobierno del dato)</p>
      </div>

      <div className="tarjeta flex flex-wrap items-center gap-3 p-4">
        <label className="text-sm text-slate-700">Alcance
          <select className="ml-2 rounded-lg border border-hoja-100 px-2 py-1 text-sm" value={importId} onChange={(e) => setImportId(e.target.value)}>
            <option value="">Todas las importaciones</option>
            {previas.map((p) => <option key={p.import_id} value={p.import_id}>{p.archivo} · {fecha(p.importado_en)}</option>)}
          </select>
        </label>
        {res && <span className="text-xs text-slate-500">{res.alcance.importaciones} importación(es) · {res.alcance.lotes} lotes · {res.alcance.filas.toLocaleString("es-PE")} filas revisadas</span>}
        <button className="btn-sec ml-auto" onClick={exportar}>Exportar CSV</button>
      </div>
      {error && <p className="rounded-lg bg-rojo-bg px-3 py-2 text-sm text-rojo-fg">{error}</p>}

      {res && (
        <div className="tarjeta overflow-x-auto p-4">
          <h2 className="mb-2 font-bold text-tinta">Reglas</h2>
          <table className="w-full min-w-[620px] text-sm">
            <thead className="bg-hoja-50 text-left"><tr className="etiqueta">
              <th className="px-3 py-2">Regla</th><th className="px-3 py-2">Qué exige</th><th className="px-3 py-2">Objeto</th>
              <th className="px-3 py-2">Resultado</th><th className="px-3 py-2 text-right">Registros afectados</th></tr></thead>
            <tbody className="divide-y divide-hoja-100">
              {res.reglas.map((r) => (
                <tr key={r.regla} className={r.hallazgos ? "cursor-pointer hover:bg-hoja-50" : ""} onClick={() => r.hallazgos && setFiltro(filtro === r.regla ? "" : r.regla)}>
                  <td className="px-3 py-2 font-semibold">{r.regla}</td><td className="px-3 py-2">{r.texto}</td>
                  <td className="px-3 py-2 text-slate-500">{r.objeto}</td><td className="px-3 py-2">{pill(r)}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{r.afectados || "—"}</td></tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-xs text-slate-500">Haga clic en una regla con hallazgos para filtrar el detalle. Esta pantalla solo informa: no corrige datos ni cambia el estado de Calidad.</p>
        </div>
      )}

      {res && res.total_hallazgos > 0 && (
        <div className="tarjeta space-y-2 p-4">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-bold text-tinta">Hallazgos{filtro ? ` · ${filtro}` : ""} ({visibles.length})</h2>
            {filtro && <button className="btn-sec" onClick={() => setFiltro("")}>Ver todos</button>}
          </div>
          <div className="max-h-[32rem] overflow-auto">
            <table className="w-full min-w-[760px] text-sm">
              <thead className="sticky top-0 bg-hoja-50 text-left"><tr className="etiqueta">
                <th className="px-3 py-2">Regla</th><th className="px-3 py-2">Hoja</th><th className="px-3 py-2">Fila</th><th className="px-3 py-2">Referencia</th>
                <th className="px-3 py-2">Qué pasó</th><th className="px-3 py-2">Estado</th></tr></thead>
              <tbody className="divide-y divide-hoja-100">
                {visibles.map((h, i) => (
                  <tr key={i}><td className="px-3 py-2 font-semibold">{h.regla}</td><td className="px-3 py-2">{h.hoja}</td>
                    <td className="px-3 py-2 tabular-nums">{filaTxt(h)}{h.cantidad > 1 && <span className="ml-1 text-xs text-slate-500">({h.cantidad} lecturas)</span>}</td>
                    <td className="px-3 py-2 font-mono text-xs">{h.referencia}</td><td className="px-3 py-2">{h.detalle}</td>
                    <td className={`px-3 py-2 text-xs font-semibold ${h.estado === "NO CARGADA" ? "text-rojo-fg" : "text-ambar-fg"}`}>{h.estado === "NO CARGADA" ? "No cargada" : "Cargada con marca"}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-xs text-slate-500">«Fila» es la fila del Excel (la 1 es la descripción del objeto y la 2 los encabezados). Los datos de origen no se borran ni se corrigen.</p>
        </div>
      )}
    </div>
  );
}
