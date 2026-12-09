import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { CartesianGrid, ComposedChart, Legend, Line, ReferenceLine, ResponsiveContainer, Scatter, Tooltip, XAxis, YAxis } from "recharts";
import { api, fecha, leerSesion } from "../api";

// Fase 6 · AI-M01 (marcas), AI-M02 (puntaje y anomalías) y regla de umbral. Brechas: GAP-B02 · GAP-B04 · GAP-T01 · GAP-T04 · GAP-T06.
interface Estado { disponible: boolean; version: string; error: string | null }
interface Punto {
  punto: string; zona: string; equipos: string[]; lecturas: number; desde: string; hasta: string; minimo: number; maximo: number;
  marcas: Record<string, number>; umbral_aplica: boolean; alertas: number;
}
interface Alerta {
  alerta_id: string; tipo: string; origen: string; punto: string; zona: string; alertado_en: string; inicio: string; fin: string | null;
  valor_max: number | null; explicacion: string; model_version: string | null; estado: string; ml_anticipo_min: number | null;
  lotes_presentes: { lot_id: string; codigo_local: string | null; alias_id: string | null }[];
  cierre: { resultado: string; causa: string; comentario: string | null; cerrada_por: string; rol: string; cerrada_en: string } | null;
}
interface Precision { confirmadas: number; descartadas: number; abiertas: number; total: number; precision: number | null;
  por_origen: Record<string, { confirmadas: number; descartadas: number; precision: number | null }> }
const CAUSAS: Record<string, string> = { COMPRESOR: "Compresor", PUERTA_ABIERTA: "Puerta abierta", SENSOR: "Sensor", CARGA_CALIENTE: "Carga caliente", OTRO: "Otro" };
const BASE = import.meta.env.VITE_API_URL || "/api";
const pctp = (x: number | null) => (x === null ? "—" : `${(100 * x).toFixed(0)} %`);
interface Serie {
  punto: string; zona: string; umbral_c: number | null; umbral_min: number; m02: Estado; nota: string; alertas: Alerta[];
  sensores: { equipo: string; lecturas: { t: string; v: number | null; marcas: string[] }[] }[];
  mediana: { t: string; v: number; score: number | null; base: number | null }[];
}

const TIPO: Record<string, string> = {
  UMBRAL_TEMPERATURA: "Regla de umbral", ANOMALIA_SUGERIDA: "AI-M02 · anomalía sugerida", PREFRIO_LENTO: "AI-M02 · pre-enfriamiento lento",
};
const COLORES = ["#7c3aed", "#0d9488", "#d97706", "#2563eb"];
const hora = (t: number) => new Date(t).toLocaleString("es-PE", { timeZone: "America/Lima", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false });

export default function CadenaFrio() {
  const [puntos, setPuntos] = useState<Punto[]>([]);
  const [m02, setM02] = useState<Estado | null>(null);
  const [sel, setSel] = useState("");
  const [serie, setSerie] = useState<Serie | null>(null);
  const [error, setError] = useState("");
  const rol = leerSesion()?.rol;
  const [recalculando, setRecalculando] = useState(false);
  const [prec, setPrec] = useState<Precision | null>(null);
  const [form, setForm] = useState<Record<string, { causa: string; comentario: string }>>({});
  const puedeCerrar = rol === "planta" || rol === "calidad";
  const cargarPrecision = () => api<Precision>("/frio/precision").then(setPrec).catch(() => undefined);
  useEffect(() => { cargarPrecision(); }, []);

  async function cerrar(a: Alerta, resultado: "CONFIRMADA" | "DESCARTADA") {
    const f = form[a.alerta_id] ?? { causa: "", comentario: "" };
    if (!f.causa) return setError("Elija la causa antes de cerrar la alerta");
    if (!window.confirm(`¿${resultado === "CONFIRMADA" ? "Confirmar" : "Descartar"} esta alerta? Queda registrada con su usuario y hora y no se puede cambiar. No cambia el estado de Calidad de ningún lote.`)) return;
    setError("");
    try {
      await api(`/frio/alertas/${encodeURIComponent(a.alerta_id)}/cierre`, { method: "POST", body: JSON.stringify({ resultado, causa: f.causa, comentario: f.comentario || null }) });
      setSerie(await api<Serie>(`/frio/serie?punto=${encodeURIComponent(sel)}`));
      cargarPuntos(); cargarPrecision();
    } catch (e) { setError((e as Error).message); }
  }

  async function exportar(formato: "csv" | "xlsx", solo: "etiquetas" | "alertas") {
    const r = await fetch(`${BASE}/frio/export?formato=${formato}&solo=${solo}`, { headers: { Authorization: `Bearer ${leerSesion()?.token}` } });
    if (!r.ok) return setError("No se pudo exportar");
    const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(await r.blob()), download: `frio_${solo}.${formato}` });
    a.click();
    URL.revokeObjectURL(a.href);
  }

  const cargarPuntos = () => api<{ items: Punto[]; m02: Estado }>("/frio/puntos").then((d) => {
    setPuntos(d.items); setM02(d.m02);
    setSel((s) => s || d.items.find((p) => p.alertas)?.punto || d.items[0]?.punto || "");
  }).catch((e) => setError(e.message));
  useEffect(() => { cargarPuntos(); }, []);
  useEffect(() => { if (sel) { setSerie(null); api<Serie>(`/frio/serie?punto=${encodeURIComponent(sel)}`).then(setSerie).catch((e) => setError(e.message)); } }, [sel]);

  async function recalcular() {
    setRecalculando(true);
    try { await api("/frio/recalcular", { method: "POST" }); await cargarPuntos(); if (sel) setSerie(await api<Serie>(`/frio/serie?punto=${encodeURIComponent(sel)}`)); }
    catch (e) { setError((e as Error).message); } finally { setRecalculando(false); }
  }

  const datos = useMemo(() => {
    if (!serie) return [];
    const m = new Map<number, Record<string, number | null>>();
    const fila = (t: string) => { const k = new Date(t).getTime(); if (!m.has(k)) m.set(k, { t: k }); return m.get(k)!; };
    serie.sensores.forEach((s) => s.lecturas.forEach((l) => { fila(l.t)[s.equipo] = l.v; }));
    serie.mediana.forEach((x) => { const f = fila(x.t); f.mediana = x.v; f.score = x.score; f.base = x.base; });
    return Array.from(m.values()).sort((a, b) => (a.t as number) - (b.t as number));
  }, [serie]);
  const marcas = useMemo(() => !serie ? [] : serie.sensores.flatMap((s) => s.lecturas.filter((l) => l.marcas.length && l.v !== null)
    .map((l) => ({ t: new Date(l.t).getTime(), v: l.v as number, equipo: s.equipo, marcas: l.marcas.join(" · ") }))), [serie]);
  const actual = puntos.find((p) => p.punto === sel);
  const conScore = datos.some((d) => d.score !== null && d.score !== undefined);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-tinta">Cadena de frío</h1>
        <p className="text-sm text-slate-500">Brechas que atiende: GAP-B02 · GAP-B04 · GAP-T01 · GAP-T04 · GAP-T06 · lecturas importadas (los sintéticos siguen con AI-M04)</p>
      </div>
      <p className="rounded-lg bg-hoja-50 px-3 py-2 text-sm text-slate-700">
        La <strong>regla de umbral</strong> (más de 2,0 °C durante ≥ 15 min) se aplica solo en <strong>cámara y contenedor</strong>, nunca en el túnel, y siempre está activa.
        <strong> AI-M02</strong> es un <strong>método estadístico robusto</strong> (mediana y MAD), <strong>no un modelo entrenado</strong>: sugiere anomalías y pre-enfriamiento lento.
        Ni la regla ni AI-M02 cambian el estado de Calidad ni ponen un lote en HOLD.
      </p>
      {m02 && !m02.disponible && (
        <p className="rounded-lg border-2 border-ambar-fg bg-ambar-bg px-3 py-2 text-sm font-semibold text-ambar-fg">
          AI-M02 (método estadístico) no disponible: la regla de umbral sigue activa y sus alertas se muestran igual.{m02.error ? ` Detalle: ${m02.error}` : ""}
        </p>
      )}
      {error && <p className="rounded-lg bg-rojo-bg px-3 py-2 text-sm text-rojo-fg">{error}</p>}

      {prec && (
        <div className="tarjeta flex flex-wrap items-center gap-x-6 gap-y-2 p-3 text-sm">
          <span title="confirmadas ÷ (confirmadas + descartadas)"><span className="etiqueta">Precisión de las alertas</span> <strong className="text-xl text-tinta">{pctp(prec.precision)}</strong></span>
          <span className="text-slate-600">{prec.confirmadas} confirmadas · {prec.descartadas} descartadas · {prec.abiertas} abiertas</span>
          <span className="text-xs text-slate-500">Regla {pctp(prec.por_origen.REGLA?.precision ?? null)} · AI-M02 {pctp(prec.por_origen["AI-M02"]?.precision ?? null)}</span>
          <span className="ml-auto flex flex-wrap gap-2">
            <button className="btn-sec px-3 py-1" onClick={() => exportar("csv", "etiquetas")}>Etiquetas CSV</button>
            <button className="btn-sec px-3 py-1" onClick={() => exportar("xlsx", "etiquetas")}>Etiquetas XLSX</button>
            <button className="btn-sec px-3 py-1" onClick={() => exportar("xlsx", "alertas")}>Alertas XLSX</button>
          </span>
        </div>
      )}

      <div className="tarjeta flex flex-wrap items-center gap-3 p-3">
        <label className="text-sm text-slate-700">Punto
          <select className="campo ml-2" value={sel} onChange={(e) => setSel(e.target.value)} aria-label="Punto">
            {puntos.map((p) => <option key={p.punto} value={p.punto}>{p.punto} · {p.zona}{p.alertas ? ` · ${p.alertas} alerta(s)` : ""}</option>)}
          </select>
        </label>
        {actual && <span className="text-xs text-slate-500">{actual.equipos.length} sensor(es) · {actual.lecturas.toLocaleString("es-PE")} lecturas · {actual.minimo.toFixed(1)}–{actual.maximo.toFixed(1)} °C
          {Object.entries(actual.marcas).filter(([, n]) => n).map(([k, n]) => ` · ${k} ${n}`).join("")}</span>}
        {(rol === "data_steward" || rol === "calidad") && <button className="btn-sec ml-auto" onClick={recalcular} disabled={recalculando}>{recalculando ? "Recalculando…" : "Recalcular"}</button>}
      </div>

      {!puntos.length && !error && <p className="tarjeta p-6 text-center text-slate-500">Sin lecturas importadas. Importe la captura diaria para ver la cadena de frío.</p>}

      {serie && (
        <div className="tarjeta space-y-2 p-4">
          <h2 className="font-bold text-tinta">{serie.punto} · {serie.zona}</h2>
          <div className="h-80 w-full">
            <ResponsiveContainer>
              <ComposedChart data={datos} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="t" type="number" scale="time" domain={["dataMin", "dataMax"]} tickFormatter={hora} tick={{ fontSize: 11 }} minTickGap={50} />
                <YAxis yAxisId="c" tick={{ fontSize: 11 }} unit=" °C" domain={["auto", "auto"]} />
                {conScore && <YAxis yAxisId="s" orientation="right" tick={{ fontSize: 11 }} domain={[0, "auto"]} />}
                <Tooltip labelFormatter={(t) => `${hora(Number(t))} (Lima)`} formatter={(v: number, n: string) => [typeof v === "number" ? v.toFixed(2) : v, n === "score" ? "puntaje AI-M02" : n]} />
                <Legend />
                {serie.sensores.map((s, i) => <Line key={s.equipo} yAxisId="c" dataKey={s.equipo} stroke={COLORES[i % 4]} strokeWidth={1} dot={false} strokeOpacity={0.55} isAnimationActive={false} connectNulls={false} />)}
                <Line yAxisId="c" dataKey="mediana" name="mediana de sensores" stroke="#111827" strokeWidth={2} dot={false} isAnimationActive={false} />
                {conScore && <Line yAxisId="s" dataKey="score" name="score" stroke="#dc2626" strokeWidth={1.5} dot={false} strokeDasharray="4 2" isAnimationActive={false} connectNulls />}
                {serie.umbral_c !== null && <ReferenceLine yAxisId="c" y={serie.umbral_c} stroke="#b91c1c" strokeDasharray="6 3" label={{ value: `umbral ${serie.umbral_c} °C`, fontSize: 11, fill: "#b91c1c", position: "insideTopLeft" }} />}
                {serie.alertas.map((a) => <ReferenceLine key={a.alerta_id} yAxisId="c" x={new Date(a.alertado_en).getTime()} stroke={a.origen === "REGLA" ? "#b91c1c" : "#7c3aed"} strokeWidth={2}
                  label={{ value: a.origen === "REGLA" ? "regla" : "AI-M02", fontSize: 11, position: "top" }} />)}
                <Scatter yAxisId="c" data={marcas} dataKey="v" name="marca AI-M01" fill="#f59e0b" shape="diamond" isAnimationActive={false} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
          <p className="text-xs text-slate-500">
            {serie.umbral_c === null ? "Túnel: no se aplica la regla de umbral (la carga entra caliente); solo se vigila el pre-enfriamiento. " : ""}
            Los rombos son marcas de AI-M01 (SALTO_IMPOSIBLE, HORA_SIN_ZONA, SILENCIO…): señalan una lectura sospechosa y el valor medido no se modifica. Horas de Lima. {serie.nota}
          </p>
        </div>
      )}

      {serie && (
        <div className="tarjeta space-y-2 p-4">
          <h2 className="font-bold text-tinta">Alertas de {serie.punto} ({serie.alertas.length})</h2>
          {!serie.alertas.length && <p className="text-sm text-slate-500">Sin alertas en este punto.</p>}
          <ul className="divide-y divide-hoja-100 text-sm">
            {serie.alertas.map((a) => (
              <li key={a.alerta_id} className="space-y-1 py-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${a.origen === "REGLA" ? "bg-rojo-bg text-rojo-fg" : "bg-arandano-600/10 text-arandano-700"}`}>{TIPO[a.tipo] ?? a.tipo}</span>
                  <span className="text-xs text-slate-500">avisó {fecha(a.alertado_en)} · desde {fecha(a.inicio)}{a.fin ? ` hasta ${fecha(a.fin)}` : " · sigue abierta"} · {a.estado}</span>
                  {a.ml_anticipo_min != null && <span className="rounded-full bg-hoja-50 px-2.5 py-0.5 text-xs font-semibold text-hoja-800">ML anticipó {Math.round(a.ml_anticipo_min)} min</span>}
                </div>
                <p className="text-slate-700">{a.explicacion}</p>
                {a.cierre && (
                  <p className="rounded-lg bg-hoja-50 px-3 py-1.5 text-xs text-hoja-800">
                    <strong>{a.cierre.resultado}</strong> · causa {CAUSAS[a.cierre.causa] ?? a.cierre.causa}{a.cierre.comentario ? ` · «${a.cierre.comentario}»` : ""} · {a.cierre.cerrada_por} ({a.cierre.rol}) · {fecha(a.cierre.cerrada_en)}
                  </p>
                )}
                {!a.cierre && puedeCerrar && (
                  <div className="flex flex-wrap items-center gap-2 rounded-lg border border-hoja-100 p-2">
                    <select className="campo" aria-label="Causa" value={form[a.alerta_id]?.causa ?? ""} onChange={(e) => setForm({ ...form, [a.alerta_id]: { comentario: form[a.alerta_id]?.comentario ?? "", causa: e.target.value } })}>
                      <option value="">Causa…</option>
                      {Object.entries(CAUSAS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                    </select>
                    <input className="campo min-w-[12rem] flex-1" placeholder={form[a.alerta_id]?.causa === "OTRO" ? "Comentario (obligatorio)" : "Comentario (opcional)"} value={form[a.alerta_id]?.comentario ?? ""}
                      onChange={(e) => setForm({ ...form, [a.alerta_id]: { causa: form[a.alerta_id]?.causa ?? "", comentario: e.target.value } })} />
                    <button className="btn-primario px-3 py-1" onClick={() => cerrar(a, "CONFIRMADA")}>Confirmar</button>
                    <button className="btn-sec px-3 py-1" onClick={() => cerrar(a, "DESCARTADA")}>Descartar</button>
                  </div>
                )}
                {!a.cierre && !puedeCerrar && <p className="text-xs text-slate-500">Solo planta (STK-03) o calidad (STK-04) cierran alertas de frío.</p>}
                {a.lotes_presentes.length > 0 && (
                  <p className="text-xs text-slate-500">Pallets presentes en el punto: {a.lotes_presentes.map((l, i) => (
                    <span key={l.lot_id}>{i ? ", " : ""}<Link className="text-arandano-700 underline" to={`/lotes/${l.lot_id}`}>{l.codigo_local || l.alias_id || l.lot_id}</Link></span>))}.
                    Solo informativo: no cambia su estado de Calidad.</p>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
