import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { CartesianGrid, ComposedChart, Legend, Line, ReferenceArea, ResponsiveContainer, Scatter, Tooltip, XAxis, YAxis } from "recharts";
import { api, fecha, pct, Sesion, etiqueta } from "../api";
import Semaforo from "../components/Semaforo";
import { IndicadorEtapa, OrigenDestino } from "../components/Etapas";
import Trazabilidad, { TrazabilidadT } from "../components/Trazabilidad";
import { CalidadDetalle, CalidadResumen, EstadoCalidad, ETIQUETA_RIESGO, nombreOrigen } from "../components/EstadoCalidad";

interface LoteMini {
  lot_id: string; alias_id: string | null; codigo_local: string | null; tipo: string; fundo: string; variedad: string; fecha_hora: string; kg: number | null;
  origen: string; destino: string; etapa_actual: string; despachado: boolean;
}
interface Razon { texto: string; efecto: "sube" | "baja" | "info" }
interface EtapaT {
  etapa: string; nombre: string; estado: "hecha" | "actual" | "pendiente"; fecha_hora: string | null;
  eventos: { lot_id: string; alias_id: string | null; fecha_hora: string; detalle: string; rol: string | null; fuente: string | null }[];
}
interface Decision { usuario: string; decision: string; comentario: string | null; fecha: string }
interface AlertaT { alerta_id: number; tipo: string; origen: string; descripcion: string; fecha_hora: string; estado: string; decision: Decision | null }
interface Lectura { fecha_hora: string; valor: number | null; punto: string; equipo: string; estado: string; anomala: boolean }
interface DetalleT {
  trazabilidad: TrazabilidadT; calidad: CalidadDetalle; calidad_genealogia: Record<string, CalidadResumen>;
  consultado: string; es_caja: boolean; heredado_de: string | null; lote: LoteMini; mensaje?: string; hijos?: string[];
  prediccion: { prob_rechazo: number; merma_pct: number; semaforo: string; razones: Razon[]; dato_confiable: boolean; modelo: string } | null;
  etapas: EtapaT[];
  lecturas: Lectura[]; alertas: AlertaT[];
  genealogia: {
    cosechas: LoteMini[]; proceso: LoteMini | null; pallet: LoteMini | null;
    cajas: { caja_id: string; semaforo: string }[];
    contenedor: { contenedor_id: string; destino: string; fecha_hora: string } | null;
  };
}

const TIPO_ALERTA: Record<string, string> = {
  VALOR_IMPOSIBLE: "Valor imposible", SENSOR_PEGADO: "Sensor pegado", SIN_LECTURA: "Tramo sin lectura",
  ATIPICO: "Señal atípica (Isolation Forest)", RIESGO_ALTO: "Riesgo alto de rechazo",
};
const Y_MIN = -6, Y_MAX = 30;
const clamp = (v: number) => Math.max(Y_MIN, Math.min(Y_MAX, v));

function Nodo({ titulo, id, sub, activo = false }: { titulo: string; id: string; sub?: string; activo?: boolean }) {
  return (
    <div className={`rounded-lg border px-3 py-2 ${activo ? "border-arandano-600 bg-arandano-600/5" : "border-hoja-100 bg-white"}`}>
      <div className="etiqueta">{titulo}</div>
      <div className="text-sm font-semibold text-tinta">{id}</div>
      {sub && <div className="text-xs text-slate-500">{sub}</div>}
    </div>
  );
}
const Flecha = () => <div className="self-center text-slate-400 max-md:rotate-90" aria-hidden>→</div>;

// Una fila por etapa (E1..E7). E1 muestra juntos los lotes de cosecha que se unieron.
function ListaEtapas({ etapas }: { etapas: EtapaT[] }) {
  return (
    <div className="tarjeta p-4">
      <h2 className="font-bold text-tinta">Etapas del proceso</h2>
      <ol className="mt-3 space-y-3 border-l-2 border-hoja-100 pl-4">
        {etapas.map((e) => (
          <li key={e.etapa} className={`relative ${e.estado === "pendiente" ? "opacity-50" : ""}`}>
            <span className={`absolute -left-[23px] top-1 h-3 w-3 rounded-full border-2 border-white ${
              e.estado === "actual" ? "bg-arandano-700 ring-4 ring-arandano-600/20" : e.estado === "hecha" ? "bg-hoja-600" : "bg-hoja-100"}`} />
            <div className="flex flex-wrap items-center gap-2 text-sm font-semibold">
              {e.etapa} · {e.nombre}
              {e.estado === "actual" && <span className="rounded bg-arandano-700 px-1.5 py-0.5 text-[10px] font-bold text-white">AQUÍ ESTÁ</span>}
            </div>
            {e.eventos.length === 0 ? (
              <div className="text-xs text-slate-500">Pendiente</div>
            ) : (
              e.eventos.map((ev) => (
                <div key={ev.lot_id} className="text-xs text-slate-500">{fecha(ev.fecha_hora)} · {ev.alias_id ?? ev.lot_id} · {ev.detalle}{ev.rol ? ` · ${ev.rol}` : ""}{ev.fuente ? ` · ${ev.fuente}` : ""}</div>
              ))
            )}
          </li>
        ))}
      </ol>
    </div>
  );
}

function BloqueCalidad({ c }: { c: CalidadDetalle }) {
  const alerta = c.heredado || c.decisiones_sin_autoridad.length > 0;
  return (
    <div className={`rounded-lg border px-3 py-2 text-sm ${c.heredado ? "border-rojo-fg bg-rojo-bg text-rojo-fg" : "border-hoja-100 bg-hoja-50 text-slate-700"}`}>
      <div className="font-semibold">Estado de Calidad (STK-04) · solo lectura</div>
      <p>{c.explicacion}{c.hereda_de && <> Origen del HOLD: <Link className="underline" to={`/lotes/${c.hereda_de.lot_id}`}>{nombreOrigen(c.hereda_de)}</Link>.</>}</p>
      {c.decisiones_sin_autoridad.map((x) => (
        <p key={x.qa_id} className="text-xs">{x.qa_id}: {x.estado} registrado por «{x.decidido_por ?? "sin aprobador"}»: solo STK-04 decide el estado, no cuenta (DQ-04).</p>
      ))}
      {!alerta && c.qa_id && <p className="text-xs">Registro {c.qa_id}.</p>}
    </div>
  );
}

function Cabecera({ d, children }: { d: DetalleT; children?: React.ReactNode }) {
  const tipo = { COSECHA: "Lote de cosecha", PROCESO: "Lote de proceso", PALLET: "Pallet" }[d.lote.tipo] ?? d.lote.tipo;
  return (
    <div className="space-y-2">
      <Link to="/lotes" className="text-sm text-arandano-700 hover:underline">← Lotes</Link>
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-bold text-tinta">{etiqueta(d.lote)}</h1>
        <EstadoCalidad c={d.calidad} grande />
      </div>
      <p className="text-sm text-slate-500">Brechas que atiende: GAP-B02 (linaje E1–E7) · GAP-D01 (padres e hijos) · GAP-A02 (historial del lote)</p>
      <BloqueCalidad c={d.calidad} />
      {children && <div className="flex flex-wrap items-center gap-3 rounded-lg border border-hoja-100 px-3 py-2">
        <span className="etiqueta">{ETIQUETA_RIESGO}</span>{children}</div>}
      <p className="text-sm text-slate-500">{tipo} · {d.lote.variedad} · registrado {fecha(d.lote.fecha_hora)}</p>
      <p className="break-all font-mono text-xs text-slate-400">lot_id {d.lote.lot_id}{d.lote.codigo_local ? ` · código local ${d.lote.codigo_local}` : ""}</p>
      <OrigenDestino origen={d.lote.origen} destino={d.lote.destino} />
    </div>
  );
}

export default function Detalle({ sesion }: { sesion: Sesion }) {
  const { id = "" } = useParams();
  const [d, setD] = useState<DetalleT | null>(null);
  const [error, setError] = useState("");
  const [comentario, setComentario] = useState<Record<number, string>>({});
  const [enviando, setEnviando] = useState<number | null>(null);

  const cargar = () => api<DetalleT>(`/lotes/${encodeURIComponent(id)}`).then(setD).catch((e) => setError(e.message));
  useEffect(() => {
    setD(null);
    setError("");
    cargar();
  }, [id]);

  async function decidir(a: AlertaT, decision: "CONFIRMA" | "DESCARTA") {
    const accion = decision === "CONFIRMA" ? "confirmar" : "descartar";
    if (!window.confirm(`¿Seguro que desea ${accion} esta alerta? Quedará registrado con su usuario y la hora, y no se puede cambiar.`)) return;
    setEnviando(a.alerta_id);
    try {
      await api(`/alertas/${a.alerta_id}/decision`, { method: "POST", body: JSON.stringify({ decision, comentario: comentario[a.alerta_id] || null }) });
      await cargar();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setEnviando(null);
    }
  }

  if (error && !d) return <p className="text-rojo-fg">{error} · <Link className="underline" to="/lotes">volver</Link></p>;
  if (!d) return <p className="text-slate-500">Cargando lote…</p>;
  if (!d.prediccion || !d.genealogia.pallet)
    return (
      <div className="space-y-5">
        <Cabecera d={d} />
        <IndicadorEtapa actual={d.lote.etapa_actual} />
        <div className="tarjeta space-y-2 p-4">
          <p className="text-sm text-slate-600">{d.mensaje}</p>
          {!!d.hijos?.length && (
            <div className="flex flex-wrap items-center gap-2">
              <span className="etiqueta">Continúa en:</span>
              {d.hijos.map((h) => <Link key={h} className="btn-sec px-3 py-1" to={`/lotes/${h}`}>{h}</Link>)}
            </div>
          )}
        </div>
        <ListaEtapas etapas={d.etapas} />
        <Trazabilidad t={d.trazabilidad} />
      </div>
    );

  const p = d.prediccion;
  const g = d.genealogia;
  const datos = d.lecturas.map((l) => ({
    t: fecha(l.fecha_hora),
    valor: l.valor !== null && !l.anomala ? l.valor : null,
    anomalia: l.anomala ? (l.valor === null ? 0 : clamp(l.valor)) : null,
    real: l.valor, punto: l.punto, equipo: l.equipo, estado: l.estado,
  }));

  return (
    <div className="space-y-5">
      <div>
        <Cabecera d={d}>
          <Semaforo valor={p.semaforo} grande />
          {!p.dato_confiable && (
            <span className="rounded-full bg-arandano-700 px-3 py-1 text-xs font-bold text-white">Baja confianza: dato no confiable</span>
          )}
        </Cabecera>
        {d.es_caja && (
          <p className="mt-2 rounded-lg bg-hoja-100 px-3 py-2 text-sm text-hoja-800">
            Consultó la caja <strong>{d.consultado}</strong>: hereda el resultado de su pallet <strong>{d.heredado_de}</strong>.
          </p>
        )}
      </div>

      <IndicadorEtapa actual={d.lote.etapa_actual} />

      {!p.dato_confiable && (
        <div className="rounded-xl border-2 border-arandano-600 bg-arandano-600/5 p-4">
          <div className="font-bold text-arandano-700">⚠ Dato no confiable</div>
          <p className="text-sm text-slate-700">Se detectaron lecturas de temperatura anómalas en este pallet. La predicción usa solo lecturas válidas; verifique el sensor antes de decidir.</p>
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="tarjeta p-4 lg:col-span-1">
          <h2 className="font-bold text-tinta">Riesgo estimado</h2>
          <div className="mt-3 grid grid-cols-2 gap-3">
            <div>
              <div className="etiqueta">Prob. de rechazo</div>
              <div className="text-3xl font-black tabular-nums">{pct(100 * p.prob_rechazo)}</div>
            </div>
            <div>
              <div className="etiqueta">Merma estimada</div>
              <div className="text-3xl font-black tabular-nums">{pct(p.merma_pct, 2)}</div>
            </div>
          </div>
          <h3 className="etiqueta mt-4">Razones principales</h3>
          <ol className="mt-2 space-y-2">
            {p.razones.map((r, i) => (
              <li key={i} className="flex gap-2 text-sm">
                <span className={`mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full text-xs font-bold ${r.efecto === "sube" ? "bg-rojo-bg text-rojo-fg" : r.efecto === "baja" ? "bg-verde-bg text-verde-fg" : "bg-slate-100 text-slate-600"}`}
                  title={r.efecto === "sube" ? "Sube el riesgo" : r.efecto === "baja" ? "Baja el riesgo" : "Información"}>
                  {r.efecto === "sube" ? "↑" : r.efecto === "baja" ? "↓" : "i"}
                </span>
                <span>{r.texto}</span>
              </li>
            ))}
          </ol>
          <p className="mt-3 text-xs text-slate-500">↑ sube el riesgo · ↓ lo baja · Modelo: {p.modelo} (explicación SHAP)</p>
        </div>

        <div className="tarjeta p-4 lg:col-span-2">
          <h2 className="font-bold text-tinta">Temperatura de pulpa</h2>
          <p className="text-xs text-slate-500">Franja verde: objetivo -0,5 a 0,5 °C. Puntos morados: lecturas anómalas (valores extremos recortados al eje; sin dato se marca en 0).</p>
          <div className="mt-2 h-72">
            <ResponsiveContainer>
              <ComposedChart data={datos} margin={{ left: -15, right: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#dfeae2" />
                <ReferenceArea y1={-0.5} y2={0.5} fill="#22a053" fillOpacity={0.15} />
                <XAxis dataKey="t" tick={{ fontSize: 10 }} interval="preserveStartEnd" minTickGap={40} />
                <YAxis domain={[Y_MIN, Y_MAX]} tick={{ fontSize: 11 }} unit="°" />
                <Tooltip
                  content={({ active, payload }) => {
                    if (!active || !payload?.length) return null;
                    const x = payload[0].payload as (typeof datos)[number];
                    return (
                      <div className="rounded-lg border border-hoja-100 bg-white p-2 text-xs shadow">
                        <div className="font-semibold">{x.t}</div>
                        <div>{x.equipo} · {x.punto}</div>
                        <div>{x.real === null ? "Sin dato" : `${String(x.real).replace(".", ",")} °C`} · {x.estado}</div>
                        {x.anomalia !== null && <div className="font-bold text-arandano-700">Lectura anómala</div>}
                      </div>
                    );
                  }}
                />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Line type="monotone" dataKey="valor" name="Pulpa (°C)" stroke="#2e3175" strokeWidth={2} dot={false} connectNulls={false} />
                <Scatter dataKey="anomalia" name="Lectura anómala" fill="#7c3aed" />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="tarjeta p-4">
        <h2 className="font-bold text-tinta">Genealogía: lote → pallet → cajas → contenedor</h2>
        <div className="mt-3 flex flex-col gap-2 md:flex-row md:items-stretch">
          <div className="space-y-2">
            {g.cosechas.map((c) => <Nodo key={c.lot_id} titulo="Lote cosecha" id={etiqueta(c)} sub={`${c.fundo} · ${c.kg ?? "—"} kg`} />)}
          </div>
          <Flecha />
          {g.proceso && <Nodo titulo="Lote proceso (merge)" id={etiqueta(g.proceso)} sub={fecha(g.proceso.fecha_hora)} />}
          <Flecha />
          <Nodo titulo="Pallet (split)" id={etiqueta(g.pallet!)} sub={`Riesgo AI-M04 ${p.semaforo} · Calidad ${d.calidad.estado}${d.calidad.heredado ? " (heredado)" : ""}`} activo />
          <Flecha />
          <div className="rounded-lg border border-hoja-100 bg-white px-3 py-2 md:max-w-xs">
            <div className="etiqueta">{g.cajas.length} cajas (heredan el riesgo estimado y el estado de Calidad del pallet)</div>
            <div className="mt-1 flex flex-wrap gap-1">
              {g.cajas.map((c) => (
                <Link key={c.caja_id} to={`/lotes/${c.caja_id}`} title={`${c.caja_id}: ${c.semaforo}`}
                  className={`h-4 w-4 rounded ${c.semaforo === "ROJO" ? "bg-rojo-dot" : c.semaforo === "AMARILLO" ? "bg-ambar-dot" : "bg-verde-dot"}`} />
              ))}
            </div>
          </div>
          <Flecha />
          {g.contenedor ? (
            <Nodo titulo="Contenedor" id={g.contenedor.contenedor_id} sub={`Destino ${g.contenedor.destino}`} />
          ) : (
            <Nodo titulo="Contenedor" id="Aún sin asignar" sub={`Destino previsto ${d.lote.destino ?? "sin destino"}`} />
          )}
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <ListaEtapas etapas={d.etapas} />

        <div className="tarjeta p-4">
          <h2 className="font-bold text-tinta">Alertas</h2>
          {sesion.rol !== "calidad" && <p className="mt-1 text-xs text-slate-500">Solo Calidad puede confirmar o descartar alertas.</p>}
          {error && <p className="mt-2 text-sm text-rojo-fg">{error}</p>}
          {d.alertas.length === 0 && <p className="mt-3 text-sm text-slate-500">Sin alertas para este pallet.</p>}
          <ul className="mt-3 space-y-3">
            {d.alertas.map((a) => (
              <li key={a.alerta_id} className="rounded-lg border border-hoja-100 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm font-bold">{TIPO_ALERTA[a.tipo] ?? a.tipo}</span>
                  <span className={`rounded px-2 py-0.5 text-[11px] font-bold ${a.estado === "ABIERTA" ? "bg-ambar-bg text-ambar-fg" : "bg-slate-100 text-slate-600"}`}>{a.estado}</span>
                </div>
                <p className="mt-1 text-sm text-slate-700">{a.descripcion}</p>
                <p className="text-xs text-slate-500">Origen: {a.origen}</p>
                {a.decision && (
                  <p className="mt-2 rounded bg-hoja-50 px-2 py-1 text-xs">
                    <strong>{a.decision.decision}</strong> por {a.decision.usuario} el {fecha(a.decision.fecha)}
                    {a.decision.comentario ? ` — “${a.decision.comentario}”` : ""}
                  </p>
                )}
                {a.estado === "ABIERTA" && sesion.rol === "calidad" && (
                  <div className="mt-2 space-y-2">
                    <input className="campo w-full" placeholder="Comentario (opcional)" value={comentario[a.alerta_id] ?? ""}
                      onChange={(e) => setComentario({ ...comentario, [a.alerta_id]: e.target.value })} />
                    <div className="flex gap-2">
                      <button className="btn-primario flex-1" disabled={enviando === a.alerta_id} onClick={() => decidir(a, "CONFIRMA")}>Confirmar</button>
                      <button className="btn-sec flex-1" disabled={enviando === a.alerta_id} onClick={() => decidir(a, "DESCARTA")}>Descartar</button>
                    </div>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </div>
      </div>
      <Trazabilidad t={d.trazabilidad} />
    </div>
  );
}
