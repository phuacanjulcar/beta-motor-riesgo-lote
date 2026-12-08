// Indicador de trazabilidad: en qué etapa está el lote (E1 a E7).
export const ETAPAS: { etapa: string; nombre: string; corto: string }[] = [
  { etapa: "E1", nombre: "Cosecha en fundo", corto: "Cosecha" },
  { etapa: "E2", nombre: "Recepción y pesaje", corto: "Recepción" },
  { etapa: "E3", nombre: "Selección", corto: "Selección" },
  { etapa: "E4", nombre: "Calidad", corto: "Calidad" },
  { etapa: "E5", nombre: "Empaque y paletizado", corto: "Empaque" },
  { etapa: "E6", nombre: "Prefrío y cámara", corto: "Prefrío" },
  { etapa: "E7", nombre: "Despacho", corto: "Despacho" },
];

export const nombreEtapa = (e: string) => ETAPAS.find((x) => x.etapa === e)?.nombre ?? e;

export function EtapaChip({ etapa }: { etapa: string }) {
  const desp = etapa === "E7";
  return (
    <span
      className={`inline-flex items-center gap-1 whitespace-nowrap rounded-md px-2 py-0.5 text-xs font-semibold ${
        desp ? "bg-slate-100 text-slate-600" : "bg-arandano-600/10 text-arandano-700"
      }`}
      title={nombreEtapa(etapa)}
    >
      {etapa} · {ETAPAS.find((x) => x.etapa === etapa)?.corto}
    </span>
  );
}

export function IndicadorEtapa({ actual }: { actual: string }) {
  const idx = ETAPAS.findIndex((e) => e.etapa === actual);
  const despachado = actual === "E7";
  return (
    <div className="tarjeta p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-bold text-tinta">¿Dónde está el lote?</h2>
        <span className="text-sm text-slate-600">
          {despachado ? "Despachado" : "En curso"} · etapa actual: <strong>{actual} {nombreEtapa(actual)}</strong>
        </span>
      </div>
      <ol className="mt-4 grid grid-cols-7 gap-1" aria-label="Etapas del lote">
        {ETAPAS.map((e, i) => {
          const estado = i < idx ? "hecha" : i === idx ? "actual" : "pendiente";
          return (
            <li key={e.etapa} className="flex flex-col items-center gap-1 text-center" aria-current={estado === "actual" ? "step" : undefined}>
              <div className="flex w-full items-center">
                <span className={`h-1 flex-1 ${i === 0 ? "opacity-0" : i <= idx ? "bg-hoja-600" : "bg-hoja-100"}`} />
                <span
                  className={`grid h-8 w-8 shrink-0 place-items-center rounded-full text-xs font-bold ${
                    estado === "actual"
                      ? "bg-arandano-700 text-white ring-4 ring-arandano-600/20"
                      : estado === "hecha"
                        ? "bg-hoja-600 text-white"
                        : "border-2 border-hoja-100 bg-white text-slate-400"
                  }`}
                >
                  {estado === "hecha" ? "✓" : e.etapa}
                </span>
                <span className={`h-1 flex-1 ${i === ETAPAS.length - 1 ? "opacity-0" : i < idx ? "bg-hoja-600" : "bg-hoja-100"}`} />
              </div>
              <span className={`text-[11px] leading-tight ${estado === "actual" ? "font-bold text-arandano-700" : "text-slate-500"}`}>
                <span className="hidden sm:inline">{e.corto}</span>
                <span className="sm:hidden">{estado === "actual" ? e.corto : ""}</span>
              </span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

export function OrigenDestino({ origen, destino }: { origen: string; destino: string }) {
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm">
      <span className="rounded-lg bg-hoja-100 px-2.5 py-1 text-hoja-800"><span className="etiqueta mr-1 text-hoja-700">Origen</span>{origen}</span>
      <span className="text-slate-400" aria-hidden>→</span>
      <span className="rounded-lg bg-arandano-600/10 px-2.5 py-1 text-arandano-700"><span className="etiqueta mr-1 text-arandano-700">Destino</span>{destino}</span>
    </div>
  );
}
