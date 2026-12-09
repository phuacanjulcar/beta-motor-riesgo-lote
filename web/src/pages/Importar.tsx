import { DragEvent, useEffect, useRef, useState } from "react";
import { api, fecha, leerSesion } from "../api";

// Fase 2 · GAP-A01 (intercambio por planillas) y GAP-T08 (planillas puente): carga de la captura diaria, DO-01..DO-08.
interface HojaR { objeto: string; leidas: number; cargadas: number; marcadas: number; ya_existian: number; no_cargadas: number }
interface Totales { leidas: number; cargadas: number; marcadas: number; ya_existian: number; no_cargadas: number; con_hallazgos: number }
interface Resultado {
  import_id: string | null; repetido: boolean; sin_datos: boolean; mensaje: string; hojas: Record<string, HojaR>; totales: Totales;
  hallazgos_por_regla: Record<string, number>; hojas_ignoradas: string[]; hojas_faltantes: string[];
  estructura: { hoja: string; regla: string; detalle: string }[];
}
interface Hallazgo { hoja: string; fila: number; clave: string | null; estado: string; regla: string; detalle: string }
interface Previa { import_id: string; archivo: string; importado_por: string; importado_en: string; totales: Totales | null }

const BASE = import.meta.env.VITE_API_URL || "/api";
const REGLAS: Record<string, string> = {
  "DQ-01": "lot_id único", "DQ-02": "sin hijo huérfano", "DQ-03": "evento completo", "DQ-04": "resultado de Calidad con aprobador STK-04",
  "DQ-05": "lectura completa (°C, zona, equipo)", "DQ-06": "sin event_id duplicado", "GR-02": "kg aportado en MERGE",
  "T-STD-06": "hora con zona", "T-STD-08": "formato de lot_id", CONFLICTO: "ya existe con otros datos", ESTRUCTURA: "encabezados",
};

export default function Importar() {
  const [res, setRes] = useState<Resultado | null>(null);
  const [hall, setHall] = useState<Hallazgo[]>([]);
  const [previas, setPrevias] = useState<Previa[]>([]);
  const [error, setError] = useState("");
  const [cargando, setCargando] = useState(false);
  const [arrastrando, setArrastrando] = useState(false);
  const entrada = useRef<HTMLInputElement>(null);

  const cargarPrevias = () => api<{ items: Previa[] }>("/import").then((d) => setPrevias(d.items)).catch(() => undefined);
  useEffect(() => { cargarPrevias(); }, []);

  async function descargarPlantilla() {
    const r = await fetch(`${BASE}/import/plantilla`, { headers: { Authorization: `Bearer ${leerSesion()?.token}` } });
    if (!r.ok) return setError("No se pudo descargar la plantilla");
    const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(await r.blob()), download: "Beta_Captura_Diaria_PLANTILLA.xlsx" });
    a.click();
    URL.revokeObjectURL(a.href);
  }

  async function subir(archivos: FileList | File[]) {
    if (!archivos.length) return;
    setError(""); setRes(null); setHall([]); setCargando(true);
    try {
      const f = new FormData();
      Array.from(archivos).forEach((a) => f.append("archivos", a));
      const r = await api<Resultado>("/import", { method: "POST", body: f });
      setRes(r);
      if (r.import_id) {
        api<{ items: Hallazgo[] }>(`/import/${r.import_id}/hallazgos?size=200`).then((d) => setHall(d.items)).catch(() => undefined);
        cargarPrevias();
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setCargando(false);
      if (entrada.current) entrada.current.value = "";
    }
  }

  const soltar = (e: DragEvent) => { e.preventDefault(); setArrastrando(false); subir(e.dataTransfer.files); };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-tinta">Importar captura diaria</h1>
        <p className="text-sm text-slate-500">Brechas que atiende: GAP-A01 (intercambio por planillas) · GAP-T08 (planillas puente)</p>
      </div>

      <div className="tarjeta space-y-3 p-4">
        <div className="flex flex-wrap items-center gap-3">
          <p className="flex-1 text-sm text-slate-700">
            Cargue la plantilla (<strong>.xlsx</strong>, una hoja por objeto DO-01…DO-08) o un <strong>.csv por hoja</strong> con el nombre de la hoja.
            Ninguna fila se borra ni se corrige: las que fallan una regla se <strong>reportan</strong> con su hoja, fila y regla.
          </p>
          <button className="btn-sec" onClick={descargarPlantilla}>Descargar plantilla</button>
        </div>
        <div
          onDragOver={(e) => { e.preventDefault(); setArrastrando(true); }} onDragLeave={() => setArrastrando(false)} onDrop={soltar}
          onClick={() => entrada.current?.click()} role="button" tabIndex={0} onKeyDown={(e) => e.key === "Enter" && entrada.current?.click()}
          className={`grid cursor-pointer place-items-center rounded-xl border-2 border-dashed px-4 py-10 text-center ${arrastrando ? "border-arandano-600 bg-arandano-600/5" : "border-hoja-100 bg-hoja-50"}`}>
          <div className="space-y-1">
            <div className="text-sm font-semibold text-tinta">{cargando ? "Importando…" : "Arrastre aquí el Excel o haga clic para elegirlo"}</div>
            <div className="text-xs text-slate-500">Beta_Captura_Diaria_*.xlsx · máximo 25 MB · los datos del ejemplo son simulados</div>
          </div>
          <input ref={entrada} type="file" multiple accept=".xlsx,.csv" className="hidden" onChange={(e) => e.target.files && subir(e.target.files)} />
        </div>
        {error && <p className="rounded-lg bg-rojo-bg px-3 py-2 text-sm text-rojo-fg">{error}</p>}
      </div>

      {res && (
        <div className="tarjeta space-y-4 p-4">
          <p className={`rounded-lg px-3 py-2 text-sm ${res.sin_datos || res.repetido ? "bg-ambar-bg text-ambar-fg" : "bg-hoja-50 text-hoja-800"}`}>{res.mensaje}</p>
          {!res.sin_datos && (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
              {([["Leídas", res.totales.leidas], ["Cargadas", res.totales.cargadas], ["Ya existían", res.totales.ya_existian],
                 ["Cargadas con marca", res.totales.marcadas], ["No cargadas", res.totales.no_cargadas]] as [string, number][]).map(([t, v]) => (
                <div key={t} className="rounded-lg border border-hoja-100 p-3"><div className="etiqueta">{t}</div><div className="text-2xl font-black text-tinta">{v.toLocaleString("es-PE")}</div></div>
              ))}
            </div>
          )}
          {res.estructura.map((e) => <p key={e.hoja} className="rounded-lg bg-rojo-bg px-3 py-2 text-sm text-rojo-fg"><strong>{e.hoja}:</strong> {e.detalle}</p>)}
          <div className="overflow-x-auto">
            <table className="w-full min-w-[520px] text-sm">
              <thead className="bg-hoja-50 text-left"><tr className="etiqueta">
                <th className="px-3 py-2">Hoja</th><th className="px-3 py-2">Objeto</th><th className="px-3 py-2 text-right">Leídas</th>
                <th className="px-3 py-2 text-right">Cargadas</th><th className="px-3 py-2 text-right">Con marca</th>
                <th className="px-3 py-2 text-right">Ya existían</th><th className="px-3 py-2 text-right">No cargadas</th></tr></thead>
              <tbody className="divide-y divide-hoja-100">
                {Object.entries(res.hojas).map(([h, v]) => (
                  <tr key={h}><td className="px-3 py-2 font-semibold">{h}</td><td className="px-3 py-2 text-slate-500">{v.objeto}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{v.leidas.toLocaleString("es-PE")}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{v.cargadas.toLocaleString("es-PE")}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{v.marcadas || "—"}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{v.ya_existian || "—"}</td>
                    <td className={`px-3 py-2 text-right tabular-nums ${v.no_cargadas ? "font-bold text-rojo-fg" : ""}`}>{v.no_cargadas || "—"}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
          {res.hojas_ignoradas.length > 0 && <p className="text-xs text-slate-500">Hojas que no son de datos (ignoradas): {res.hojas_ignoradas.join(", ")}.</p>}
          {res.hojas_faltantes.length > 0 && <p className="text-xs text-slate-500">Hojas que no venían en el archivo: {res.hojas_faltantes.join(", ")}.</p>}
        </div>
      )}

      {res && Object.keys(res.hallazgos_por_regla).length > 0 && (
        <div className="tarjeta space-y-3 p-4">
          <h2 className="font-bold text-tinta">Hallazgos de calidad del dato</h2>
          <div className="flex flex-wrap gap-2">
            {Object.entries(res.hallazgos_por_regla).map(([r, n]) => (
              <span key={r} className="rounded-full bg-ambar-bg px-3 py-1 text-xs font-semibold text-ambar-fg">{r} · {REGLAS[r] ?? ""}: {n}</span>
            ))}
          </div>
          <div className="max-h-96 overflow-auto">
            <table className="w-full min-w-[640px] text-sm">
              <thead className="sticky top-0 bg-hoja-50 text-left"><tr className="etiqueta">
                <th className="px-3 py-2">Regla</th><th className="px-3 py-2">Hoja</th><th className="px-3 py-2">Fila</th><th className="px-3 py-2">Referencia</th>
                <th className="px-3 py-2">Qué pasó</th><th className="px-3 py-2">Estado</th></tr></thead>
              <tbody className="divide-y divide-hoja-100">
                {hall.map((h, i) => (
                  <tr key={i}><td className="px-3 py-2 font-semibold">{h.regla}</td><td className="px-3 py-2">{h.hoja}</td><td className="px-3 py-2 tabular-nums">{h.fila}</td>
                    <td className="px-3 py-2 font-mono text-xs">{h.clave}</td><td className="px-3 py-2">{h.detalle}</td>
                    <td className={`px-3 py-2 text-xs font-semibold ${h.estado === "NO_CARGADA" ? "text-rojo-fg" : "text-ambar-fg"}`}>{h.estado === "NO_CARGADA" ? "No cargada" : "Cargada con marca"}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-xs text-slate-500">Las filas «no cargadas» siguen guardadas con sus valores originales; solo no pasan a las tablas hasta que se corrijan en el origen y se reenvíen.</p>
        </div>
      )}

      {previas.length > 0 && (
        <div className="tarjeta p-4">
          <h2 className="mb-2 font-bold text-tinta">Importaciones anteriores</h2>
          <ul className="divide-y divide-hoja-100 text-sm">
            {previas.map((p) => (
              <li key={p.import_id} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2">
                <span className="font-semibold">{p.archivo}</span><span className="text-slate-500">{fecha(p.importado_en)} · {p.importado_por}</span>
                {p.totales && <span className="ml-auto text-xs text-slate-500">{p.totales.leidas} leídas · {p.totales.cargadas} cargadas · {p.totales.no_cargadas} no cargadas</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
