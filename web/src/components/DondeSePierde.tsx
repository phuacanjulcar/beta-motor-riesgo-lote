import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { pct } from "../api";

export interface MermaEtapa { clave: string; etapa: string; nombre: string; pct: number }
export interface MermaFundo { fundo: string; seleccion: number; espera: number; camara: number }

// ¿Dónde se pierde la fruta? Separa el descarte en selección (fruta no exportable)
// de las pérdidas controlables por la cadena de frío (espera antes del túnel y cámara).
export default function DondeSePierde({ etapas, porFundo }: { etapas: MermaEtapa[]; porFundo: MermaFundo[] }) {
  const sel = etapas.find((e) => e.clave === "seleccion");
  const ctrl = etapas.filter((e) => e.clave !== "seleccion");
  const totalCtrl = ctrl.reduce((a, e) => a + e.pct, 0);
  const max = Math.max(...ctrl.map((e) => e.pct), 0.01);
  return (
    <div className="tarjeta p-4">
      <h2 className="font-bold text-tinta">¿Dónde se pierde la fruta?</h2>
      <p className="text-xs text-slate-500">
        Pérdida estimada por etapa, en % del peso. La espera se calcula con la regla del caso (≈0,3 % por hora antes de enfriar: <strong>estimado [DE]</strong>, no medido);
        la cámara es el resto de la merma que estima el modelo. Datos sintéticos.
      </p>

      <div className="mt-4 grid gap-5 lg:grid-cols-2">
        <div className="space-y-4">
          <div>
            <div className="etiqueta mb-2">Pérdidas controlables por la cadena de frío · {pct(totalCtrl, 2)} en total</div>
            <ul className="space-y-3">
              {ctrl.map((e) => (
                <li key={e.clave}>
                  <div className="flex items-baseline justify-between gap-2 text-sm">
                    <span><strong>{e.etapa}</strong> · {e.nombre}</span>
                    <span className="font-bold tabular-nums">{pct(e.pct, 2)}</span>
                  </div>
                  <div className="mt-1 h-3 rounded-full bg-hoja-50">
                    <div className={`h-3 rounded-full ${e.clave === "espera" ? "bg-ambar-dot" : "bg-arandano-600"}`}
                      style={{ width: `${(e.pct / max) * 100}%` }} />
                  </div>
                </li>
              ))}
            </ul>
          </div>
          {sel && (
            <div className="rounded-lg bg-hoja-50 p-3 text-sm">
              <div className="flex items-baseline justify-between gap-2">
                <span><strong>{sel.etapa}</strong> · {sel.nombre}</span>
                <span className="font-bold tabular-nums">{pct(sel.pct, 2)}</span>
              </div>
              <p className="mt-1 text-xs text-slate-500">Fruta que no califica para exportar (se separa en selección). Se muestra aparte porque no depende del frío.</p>
            </div>
          )}
        </div>

        <div>
          <div className="etiqueta mb-2">Pérdidas controlables por fundo (%)</div>
          <div className="h-56">
            <ResponsiveContainer>
              <BarChart data={porFundo} layout="vertical" margin={{ left: 10, right: 10 }}>
                <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#dfeae2" />
                <XAxis type="number" tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="fundo" tick={{ fontSize: 12 }} width={60} />
                <Tooltip formatter={(v: number) => pct(v, 2)} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="espera" name="Espera antes del túnel" stackId="m" fill="#e0a100" />
                <Bar dataKey="camara" name="Cámara (pulpa fuera de rango)" stackId="m" fill="#3c3f8f" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
}
