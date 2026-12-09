import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, fecha, Sesion, etiqueta } from "../api";
import Semaforo from "../components/Semaforo";
import { EtapaChip } from "../components/Etapas";

interface Decision { usuario: string; decision: string; comentario: string | null; fecha: string }
interface Alerta {
  alerta_id: number; lot_id: string; alias_id: string | null; tipo: string; origen: string; descripcion: string; fecha_hora: string; estado: string;
  decision: Decision | null; fundo: string; etapa_actual: string; destino: string | null; semaforo: string | null;
}
interface Pagina { total: number; page: number; size: number; items: Alerta[]; conteo: Record<string, number> }

const TIPO: Record<string, string> = {
  VALOR_IMPOSIBLE: "Valor imposible", SENSOR_PEGADO: "Sensor pegado", SIN_LECTURA: "Tramo sin lectura",
  ATIPICO: "Señal atípica", RIESGO_ALTO: "Riesgo alto de rechazo",
};
const ESTADOS = [
  { v: "ABIERTA", t: "Abiertas" }, { v: "CONFIRMADA", t: "Confirmadas" }, { v: "DESCARTADA", t: "Descartadas" }, { v: "TODAS", t: "Todas" },
];

// Bandeja de alertas: Calidad revisa y decide aquí; el resto de roles la consulta.
export default function Alertas({ sesion }: { sesion: Sesion }) {
  const [sp, setSp] = useSearchParams();
  const estado = sp.get("estado") ?? "ABIERTA";
  const tipo = sp.get("tipo") ?? "";
  const fundo = sp.get("fundo") ?? "";
  const page = Number(sp.get("page") ?? 1);
  const [d, setD] = useState<Pagina | null>(null);
  const [error, setError] = useState("");
  const [comentario, setComentario] = useState<Record<number, string>>({});
  const [enviando, setEnviando] = useState<number | null>(null);
  const [aviso, setAviso] = useState("");

  const cargar = () => {
    const q = new URLSearchParams({ estado, page: String(page), size: "15", ...(tipo ? { tipo } : {}), ...(fundo ? { fundo } : {}) });
    return api<Pagina>(`/alertas?${q}`).then(setD).catch((e) => setError(e.message));
  };
  useEffect(() => {
    setD(null);
    cargar();
  }, [estado, tipo, fundo, page]);

  const poner = (cambios: Record<string, string>) => {
    const p = new URLSearchParams(sp);
    Object.entries(cambios).forEach(([k, v]) => (v ? p.set(k, v) : p.delete(k)));
    if (!("page" in cambios)) p.delete("page");
    setSp(p);
  };

  async function decidir(a: Alerta, decision: "CONFIRMA" | "DESCARTA") {
    const accion = decision === "CONFIRMA" ? "confirmar" : "descartar";
    if (!window.confirm(`¿Seguro que desea ${accion} la alerta del lote ${etiqueta(a)}? Quedará registrado con su usuario y la hora, y no se puede cambiar.`)) return;
    setEnviando(a.alerta_id);
    setError("");
    try {
      await api(`/alertas/${a.alerta_id}/decision`, { method: "POST", body: JSON.stringify({ decision, comentario: comentario[a.alerta_id] || null }) });
      setAviso(`Alerta del lote ${etiqueta(a)} ${decision === "CONFIRMA" ? "confirmada" : "descartada"}.`);
      await cargar();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setEnviando(null);
    }
  }

  const paginas = d ? Math.max(1, Math.ceil(d.total / d.size)) : 1;
  const esCalidad = sesion.rol === "calidad";

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold text-tinta">Alertas</h1>
        <p className="text-sm text-slate-500">Brechas que atiende: GAP-B04 (alertas con causa y cierre)</p>
        <p className="text-sm text-slate-500">
          {esCalidad
            ? "Revise cada alerta y confírmela o descártela. La decisión queda registrada con su usuario y la hora. La liberación del lote se decide fuera del sistema."
            : "Consulta de alertas. Solo Calidad puede confirmarlas o descartarlas."}
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-2" role="tablist" aria-label="Estado de la alerta">
        {ESTADOS.map((e) => {
          const n = e.v === "TODAS" ? (d ? Object.values(d.conteo).reduce((a, x) => a + x, 0) : undefined) : d?.conteo[e.v];
          const activa = e.v === estado;
          return (
            <button key={e.v} role="tab" aria-selected={activa} onClick={() => poner({ estado: e.v })}
              className={`rounded-lg px-3 py-1.5 text-sm font-semibold ${activa ? "bg-tinta text-white" : "bg-white text-slate-600 border border-hoja-100 hover:bg-hoja-50"}`}>
              {e.t} {n !== undefined && <span className="ml-1 tabular-nums opacity-75">{n}</span>}
            </button>
          );
        })}
        <div className="ml-auto flex flex-wrap gap-2">
          <select className="campo" value={tipo} onChange={(e) => poner({ tipo: e.target.value })} aria-label="Tipo de alerta">
            <option value="">Todos los tipos</option>
            <option value="DATO">Dato no confiable</option>
            <option value="RIESGO_ALTO">Riesgo alto de rechazo</option>
          </select>
          <select className="campo" value={fundo} onChange={(e) => poner({ fundo: e.target.value })} aria-label="Fundo">
            <option value="">Todos los fundos</option>
            {["Olmos", "Pacora", "Jayanca", "Ica"].map((f) => <option key={f}>{f}</option>)}
          </select>
        </div>
      </div>

      {aviso && <p className="rounded-lg bg-verde-bg px-3 py-2 text-sm text-verde-fg" role="status">{aviso}</p>}
      {error && <p className="rounded-lg bg-rojo-bg px-3 py-2 text-sm text-rojo-fg">{error}</p>}

      {!d ? (
        <p className="text-slate-500">Cargando alertas…</p>
      ) : d.items.length === 0 ? (
        <p className="tarjeta p-6 text-center text-slate-500">No hay alertas con estos filtros.</p>
      ) : (
        <ul className="space-y-3">
          {d.items.map((a) => {
            const dato = a.tipo !== "RIESGO_ALTO";
            return (
              <li key={a.alerta_id} className={`tarjeta border-l-4 p-4 ${dato ? "border-l-arandano-600" : "border-l-rojo-dot"}`}>
                <div className="flex flex-wrap items-center gap-2">
                  <span className={`rounded px-2 py-0.5 text-xs font-bold ${dato ? "bg-arandano-600/10 text-arandano-700" : "bg-rojo-bg text-rojo-fg"}`}>
                    {dato ? "Dato no confiable · " : ""}{TIPO[a.tipo] ?? a.tipo}
                  </span>
                  <Link to={`/lotes/${a.lot_id}`} className="font-semibold text-arandano-700 hover:underline" title={a.lot_id}>{etiqueta(a)}</Link>
                  {a.semaforo && <span className="flex items-center gap-1 text-xs text-slate-500" title="Riesgo estimado por AI-M04; no es el estado de Calidad">Riesgo AI-M04 <Semaforo valor={a.semaforo} /></span>}
                  <EtapaChip etapa={a.etapa_actual} />
                  <span className="text-xs text-slate-500">{a.fundo} → {(a.destino ?? "sin destino").split(",")[0]}</span>
                  <span className="ml-auto text-xs text-slate-500">{fecha(a.fecha_hora)} · {a.origen}</span>
                </div>
                <p className="mt-2 text-sm text-slate-700">{a.descripcion}</p>

                {a.decision ? (
                  <p className="mt-2 rounded bg-hoja-50 px-2 py-1 text-xs">
                    <strong>{a.decision.decision === "CONFIRMA" ? "Confirmada" : "Descartada"}</strong> por {a.decision.usuario} el {fecha(a.decision.fecha)}
                    {a.decision.comentario ? ` — “${a.decision.comentario}”` : ""}
                  </p>
                ) : esCalidad && a.estado === "ABIERTA" ? (
                  <div className="mt-3 flex flex-col gap-2 sm:flex-row">
                    <input className="campo flex-1" placeholder="Comentario (opcional)" value={comentario[a.alerta_id] ?? ""}
                      onChange={(e) => setComentario({ ...comentario, [a.alerta_id]: e.target.value })} aria-label={`Comentario para ${etiqueta(a)}`} />
                    <button className="btn-primario" disabled={enviando === a.alerta_id} onClick={() => decidir(a, "CONFIRMA")}>Confirmar</button>
                    <button className="btn-sec" disabled={enviando === a.alerta_id} onClick={() => decidir(a, "DESCARTA")}>Descartar</button>
                  </div>
                ) : null}
              </li>
            );
          })}
        </ul>
      )}

      {d && paginas > 1 && (
        <div className="flex items-center justify-between text-sm">
          <span className="text-slate-500">{d.total.toLocaleString("es-PE")} alertas · página {page} de {paginas}</span>
          <div className="flex gap-2">
            <button className="btn-sec" disabled={page <= 1} onClick={() => poner({ page: String(page - 1) })}>Anterior</button>
            <button className="btn-sec" disabled={page >= paginas} onClick={() => poner({ page: String(page + 1) })}>Siguiente</button>
          </div>
        </div>
      )}
    </div>
  );
}
