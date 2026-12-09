import { useEffect, useState } from "react";
import { api, pct } from "../api";
import AvisoSintetico from "../components/AvisoSintetico";

interface Comp { auc: number; rechazados_en_prueba: number; avisados_de_10: number | null; falsas_alarmas_por_100: number }
interface Metricas {
  fecha: string; modelo_elegido: string; criterio: string; comparacion: Record<string, Comp>;
  merma: { modelo_elegido: string; error_medio_pp: number; comparacion: Record<string, number> };
  entrenamiento: { lotes: number; desde: string; hasta: string }; prueba: { lotes: number; desde: string; hasta: string };
  umbrales: { rojo: number; amarillo: number }; alertas_dato: Record<string, number>;
}

const n = (x: number, d = 1) => x.toFixed(d).replace(".", ",");

export default function Modelo() {
  const [m, setM] = useState<Metricas | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api<Metricas>("/modelo/metricas").then(setM).catch((e) => setError(e.message));
  }, []);
  if (error) return <p className="text-rojo-fg">{error}</p>;
  if (!m) return <p className="text-slate-500">Cargando…</p>;
  const e = m.comparacion[m.modelo_elegido];

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-tinta">Sobre el modelo</h1>
        <p className="text-sm text-slate-500">Brechas que atiende: GAP-B05 (merma) · GAP-T06 (interfaces de modelos)</p>
        <p className="text-sm text-slate-500">Última actualización: {new Date(m.fecha).toLocaleString("es-PE")}</p>
      </div>
      <AvisoSintetico />

      <div className="tarjeta space-y-1 p-4 text-sm text-slate-700">
        <h2 className="font-bold text-tinta">AI-M02 · cadena de frío (importada)</h2>
        <p>
          AI-M02 es un <strong>método estadístico robusto</strong> (mediana y MAD sobre la propia serie de cada punto), <strong>no un modelo entrenado</strong>:
          no aprende de etiquetas ni de datos históricos. Sugiere anomalías y pre-enfriamiento lento; la <strong>regla de umbral</strong> (&gt; 2,0 °C durante ≥ 15 min en cámara y
          contenedor) es independiente y siempre está activa. Las etiquetas de STK-03/STK-04 solo miden qué tan útiles son sus avisos.
        </p>
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        <div className="tarjeta p-4">
          <div className="etiqueta">Detección de rechazos</div>
          <div className="mt-1 text-3xl font-black text-verde-fg">{e.avisados_de_10 !== null ? n(e.avisados_de_10) : "—"} de 10</div>
          <p className="mt-1 text-sm text-slate-600">De cada 10 lotes que terminaron rechazados, el modelo avisó (amarillo o rojo) de esa cantidad.</p>
        </div>
        <div className="tarjeta p-4">
          <div className="etiqueta">Falsas alarmas</div>
          <div className="mt-1 text-3xl font-black text-ambar-fg">{n(e.falsas_alarmas_por_100)} por 100</div>
          <p className="mt-1 text-sm text-slate-600">Lotes que el modelo marcó en riesgo pero no fueron rechazados, por cada 100 lotes.</p>
        </div>
        <div className="tarjeta p-4">
          <div className="etiqueta">Error medio de merma</div>
          <div className="mt-1 text-3xl font-black text-arandano-700">± {n(m.merma.error_medio_pp, 2)} pp</div>
          <p className="mt-1 text-sm text-slate-600">Diferencia promedio entre la merma estimada y la real, en puntos porcentuales.</p>
        </div>
      </div>

      <div className="tarjeta p-4">
        <h2 className="font-bold text-tinta">Comparación de modelos (probabilidad de rechazo)</h2>
        <p className="text-sm text-slate-600">Elegido: <strong>{m.modelo_elegido}</strong>. {m.criterio}.</p>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-[480px] text-sm">
            <thead className="bg-hoja-50 text-left"><tr className="etiqueta">
              <th className="px-3 py-2">Modelo</th><th className="px-3 py-2 text-right">AUC</th>
              <th className="px-3 py-2 text-right">Avisó de cada 10 rechazos</th><th className="px-3 py-2 text-right">Falsas alarmas / 100</th>
            </tr></thead>
            <tbody className="divide-y divide-hoja-100">
              {Object.entries(m.comparacion).map(([k, c]) => (
                <tr key={k} className={k === m.modelo_elegido ? "font-semibold" : ""}>
                  <td className="px-3 py-2">{k}{k === m.modelo_elegido && " ✓"}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{n(c.auc, 3)}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{c.avisados_de_10 !== null ? n(c.avisados_de_10) : "—"}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{n(c.falsas_alarmas_por_100)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-2 text-xs text-slate-500">Merma: {Object.entries(m.merma.comparacion).map(([k, v]) => `${k} ± ${n(v, 3)} pp`).join(" · ")} → elegido {m.merma.modelo_elegido}.</p>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <div className="tarjeta space-y-2 p-4 text-sm text-slate-700">
          <h2 className="font-bold text-tinta">Cómo se probó</h2>
          <p>Entrenamiento con los lotes más antiguos ({m.entrenamiento.lotes} pallets, {m.entrenamiento.desde} a {m.entrenamiento.hasta}); prueba con los más recientes ({m.prueba.lotes} pallets, {m.prueba.desde} a {m.prueba.hasta}). Así se simula predecir el futuro.</p>
          <p>Semáforo: <strong>ROJO</strong> si la probabilidad de rechazo es ≥ {pct(100 * m.umbrales.rojo, 0)}, <strong>AMARILLO</strong> si es ≥ {pct(100 * m.umbrales.amarillo, 0)}, si no <strong>VERDE</strong>.</p>
          <p>Las 3 razones de cada lote salen de SHAP: cuánto empuja cada variable el riesgo hacia arriba o hacia abajo.</p>
        </div>
        <div className="tarjeta space-y-2 p-4 text-sm text-slate-700">
          <h2 className="font-bold text-tinta">Datos no confiables</h2>
          <p>Reglas simples (valor imposible, sensor que repite el mismo valor 6 h, 3 h o más sin lectura) más un Isolation Forest que busca señales con comportamiento raro.</p>
          <ul className="space-y-1">
            {Object.entries(m.alertas_dato).map(([k, v]) => <li key={k}>• {k.replace("_", " ").toLowerCase()}: <strong>{v}</strong></li>)}
          </ul>
          <p className="text-xs text-slate-500">Limitación: todo es sintético. Siguiente paso: piloto con datos reales de un fundo y una cámara.</p>
        </div>
      </div>
    </div>
  );
}
