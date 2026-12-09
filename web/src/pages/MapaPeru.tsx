import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, pct, etiqueta } from "../api";
import AvisoSintetico from "../components/AvisoSintetico";
import Semaforo from "../components/Semaforo";
import { EtapaChip, ETAPAS } from "../components/Etapas";

interface Fundo {
  fundo: string; region: string; lat: number; lon: number; pallets: number; lotes_en_curso: number;
  semaforo: Record<string, number>; etapas: Record<string, number>; destinos: Record<string, number>;
  en_curso: { lot_id: string; alias_id: string | null; etapa: string; semaforo: string; prob_rechazo: number; destino: string }[];
}

// Proyección simple lon/lat → coordenadas del SVG (mapa referencial, no a escala cartográfica)
const LON0 = -81.6, LAT0 = 0.3, K = 32;
const W = (81.6 - 68.4) * K, H = (0.3 + 18.6) * K;
const px = (lon: number, lat: number) => [(lon - LON0) * K, (LAT0 - lat) * K];

// Contorno aproximado del Perú (lon, lat)
const CONTORNO: [number, number][] = [
  [-80.34, -3.39], [-80.1, -3.95], [-79.95, -4.38], [-79.3, -4.6], [-78.6, -4.4], [-78.4, -3.5], [-77.85, -2.98],
  [-76.6, -2.6], [-75.6, -1.55], [-75.25, -0.95], [-75.2, -0.05], [-74.8, -0.2], [-74.3, -0.6], [-73.6, -1.25],
  [-72.9, -2.45], [-71.7, -2.2], [-70.3, -2.6], [-70.0, -3.8], [-69.95, -4.22], [-71.2, -4.6], [-72.2, -5.1],
  [-72.9, -5.6], [-73.2, -6.4], [-73.75, -7.3], [-73.55, -8.4], [-72.95, -8.95], [-72.4, -9.5], [-71.3, -9.95],
  [-70.5, -9.45], [-70.6, -10.95], [-69.57, -10.95], [-68.68, -12.5], [-68.95, -13.3], [-68.85, -14.2],
  [-69.25, -14.6], [-69.4, -15.25], [-69.0, -15.6], [-68.8, -16.3], [-69.0, -16.6], [-69.6, -17.3], [-69.85, -18.0],
  [-70.38, -18.35], [-71.35, -17.65], [-72.1, -17.0], [-72.6, -16.6], [-73.4, -16.2], [-74.3, -15.7], [-75.15, -15.3],
  [-75.9, -14.6], [-76.3, -13.9], [-76.3, -13.3], [-76.8, -12.5], [-77.15, -12.05], [-77.65, -11.2], [-78.15, -10.15],
  [-78.5, -9.4], [-79.0, -8.4], [-79.5, -7.6], [-79.9, -6.95], [-80.7, -6.3], [-81.1, -6.05], [-80.85, -5.65],
  [-81.15, -5.15], [-81.33, -4.68], [-81.05, -4.15], [-80.6, -3.6],
];
const PATH = "M" + CONTORNO.map(([lo, la]) => px(lo, la).map((v) => v.toFixed(1)).join(",")).join("L") + "Z";

// Los tres fundos de Lambayeque están muy juntos: la ficha se separa del punto real con una línea guía
const DESPLAZA: Record<string, [number, number]> = { Olmos: [70, -45], Jayanca: [95, 10], Pacora: [60, 65], Ica: [60, -40] };
const CIUDADES: [string, number, number][] = [["Lima", -77.03, -12.05], ["Chiclayo", -79.84, -6.77], ["Piura", -80.63, -5.19], ["Arequipa", -71.54, -16.4], ["Iquitos", -73.25, -3.75]];

export default function MapaPeru() {
  const [fundos, setFundos] = useState<Fundo[]>([]);
  const [fijo, setFijo] = useState("Olmos");
  const [encima, setEncima] = useState<string | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api<{ fundos: Fundo[] }>("/mapa").then((r) => setFundos(r.fundos)).catch((e) => setError(e.message));
  }, []);

  const activo = encima ?? fijo;
  const f = fundos.find((x) => x.fundo === activo);
  const maxPallets = Math.max(1, ...fundos.map((x) => x.pallets));

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-tinta">Mapa de origen</h1>
        <p className="text-sm text-slate-500">Brechas que atiende: GAP-B02 (origen por fundo)</p>
        <p className="text-sm text-slate-500">Pase el cursor o toque un fundo para ver sus lotes. Ubicación referencial.</p>
      </div>
      <AvisoSintetico />
      {error && <p className="text-rojo-fg">{error}</p>}

      <div className="grid gap-5 lg:grid-cols-[minmax(0,460px)_1fr]">
        <div className="tarjeta overflow-hidden p-3">
          <div className="mapa-escena">
            <div className="mapa-plano relative mx-auto w-full" style={{ aspectRatio: `${W} / ${H}`, maxWidth: 440 }}>
              <svg viewBox={`0 0 ${W} ${H}`} className="absolute inset-0 h-full w-full" aria-hidden>
                <defs>
                  <linearGradient id="tierra" x1="0" y1="0" x2="1" y2="1">
                    <stop offset="0" stopColor="#e9f1eb" />
                    <stop offset="1" stopColor="#d3e3d7" />
                  </linearGradient>
                </defs>
                {/* Grosor del territorio: la misma silueta desplazada da sensación de relieve */}
                <path d={PATH} fill="#9db8a5" transform="translate(0,7)" />
                <path d={PATH} fill="url(#tierra)" stroke="#7d9c87" strokeWidth={1.5} strokeLinejoin="round" />
                <text x={20} y={H - 20} fontSize={15} fill="#5b6b61" fontStyle="italic">Océano Pacífico</text>
                {CIUDADES.map(([n, lo, la]) => {
                  const [x, y] = px(lo, la);
                  return (
                    <g key={n}>
                      <circle cx={x} cy={y} r={2.5} fill="#94a3a0" />
                      <text x={x + 5} y={y + 4} fontSize={11} fill="#8a9a92">{n}</text>
                    </g>
                  );
                })}
                {fundos.map((x) => {
                  const [ax, ay] = px(x.lon, x.lat);
                  const [dx, dy] = DESPLAZA[x.fundo] ?? [0, 0];
                  return (
                    <g key={x.fundo}>
                      <line x1={ax} y1={ay} x2={ax + dx} y2={ay + dy} stroke="#245638" strokeWidth={1.2} strokeDasharray="3 2" />
                      <circle cx={ax} cy={ay} r={4} fill="#245638" stroke="#fff" strokeWidth={1.5} />
                    </g>
                  );
                })}
              </svg>

              {fundos.map((x) => {
                const [ax, ay] = px(x.lon, x.lat);
                const [dx, dy] = DESPLAZA[x.fundo] ?? [0, 0];
                const alto = 10 + Math.round((x.pallets / maxPallets) * 14); // grosor ∝ cantidad de pallets
                const elevado = x.fundo === activo;
                return (
                  <button
                    key={x.fundo}
                    type="button"
                    className={`ficha-3d ${elevado ? "ficha-elevada" : ""}`}
                    style={{ left: `${((ax + dx) / W) * 100}%`, top: `${((ay + dy) / H) * 100}%`, ["--alto" as string]: `${alto}px` }}
                    onMouseEnter={() => setEncima(x.fundo)}
                    onMouseLeave={() => setEncima(null)}
                    onFocus={() => setEncima(x.fundo)}
                    onBlur={() => setEncima(null)}
                    onClick={() => setFijo(x.fundo)}
                    aria-pressed={fijo === x.fundo}
                    aria-label={`Fundo ${x.fundo}: ${x.pallets} pallets, ${x.lotes_en_curso} lotes en curso`}
                  >
                    <span className="block text-[13px] font-bold leading-tight">{x.fundo}</span>
                    <span className="block text-[11px] tabular-nums opacity-80">{x.lotes_en_curso} en curso</span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {f ? (
          <div className="space-y-4">
            <div className="tarjeta p-4">
              <div className="etiqueta">Fundo seleccionado</div>
              <h2 className="text-xl font-bold text-tinta">Fundo {f.fundo} <span className="text-base font-normal text-slate-500">· {f.region}</span></h2>
              <div className="mt-3 grid grid-cols-3 gap-3 text-center">
                <div className="rounded-lg bg-hoja-50 p-2"><div className="text-2xl font-black tabular-nums">{f.pallets}</div><div className="text-xs text-slate-500">pallets en la campaña</div></div>
                <div className="rounded-lg bg-hoja-50 p-2"><div className="text-2xl font-black tabular-nums text-arandano-700">{f.lotes_en_curso}</div><div className="text-xs text-slate-500">lotes en curso</div></div>
                <div className="rounded-lg bg-hoja-50 p-2"><div className="text-2xl font-black tabular-nums text-rojo-fg">{f.semaforo.ROJO}</div><div className="text-xs text-slate-500">pallets con riesgo estimado rojo (AI-M04)</div></div>
              </div>
              <div className="mt-4">
                <div className="etiqueta mb-1">Lotes por etapa (hoy)</div>
                <div className="flex flex-wrap gap-1.5">
                  {ETAPAS.map((e) => (
                    <Link key={e.etapa} to={`/etapas?etapa=${e.etapa}&fundo=${f.fundo}`}
                      className="rounded-md border border-hoja-100 px-2 py-1 text-xs hover:border-hoja-600">
                      <strong>{e.etapa}</strong> {e.corto}: <span className="tabular-nums">{f.etapas[e.etapa] ?? 0}</span>
                    </Link>
                  ))}
                </div>
              </div>
              <div className="mt-4">
                <div className="etiqueta mb-1">Destinos de sus pallets</div>
                <ul className="space-y-1 text-sm">
                  {Object.entries(f.destinos).map(([d, n]) => (
                    <li key={d} className="flex items-center gap-2">
                      <span className="w-44 shrink-0 truncate">{d}</span>
                      <span className="h-2 rounded bg-arandano-600/70" style={{ width: `${(n / f.pallets) * 100 * 2}%` }} />
                      <span className="tabular-nums text-xs text-slate-500">{n}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
            <div className="tarjeta p-4">
              <div className="flex items-baseline justify-between">
                <h3 className="font-bold text-tinta">Pallets en curso (mayor riesgo primero)</h3>
                <Link to={`/lotes?fundo=${f.fundo}`} className="text-sm text-arandano-700 hover:underline">Ver todos</Link>
              </div>
              {f.en_curso.length === 0 ? (
                <p className="mt-2 text-sm text-slate-500">No hay pallets en curso en este fundo.</p>
              ) : (
                <ul className="mt-2 divide-y divide-hoja-100">
                  {f.en_curso.map((l) => (
                    <li key={l.lot_id} className="flex flex-wrap items-center gap-2 py-2 text-sm">
                      <Link to={`/lotes/${l.lot_id}`} className="w-32 font-semibold text-arandano-700 hover:underline" title={l.lot_id}>{etiqueta(l)}</Link>
                      <EtapaChip etapa={l.etapa} />
                      <Semaforo valor={l.semaforo} />
                      <span className="tabular-nums text-xs text-slate-500">{pct(100 * l.prob_rechazo)}</span>
                      <span className="ml-auto text-xs text-slate-500">→ {l.destino}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        ) : (
          <p className="text-slate-500">Cargando mapa…</p>
        )}
      </div>
    </div>
  );
}
