// Fase 4 · Estado de Calidad (STK-04), solo lectura. NO es el semáforo del modelo: ese es «Riesgo estimado (AI-M04)».
export interface CalidadResumen { estado: string; heredado: boolean; hereda_de: { lot_id: string; alias_id: string | null; codigo_local: string | null } | null }
export interface CalidadDetalle extends CalidadResumen {
  estado_propio: string | null; qa_id: string | null; decidido_por: string | null; decidido_en: string | null; version: number | null;
  decisiones_sin_autoridad: { qa_id: string; estado: string; decidido_por: string | null }[]; explicacion: string;
}

const ESTILO: Record<string, string> = {
  HOLD: "bg-rojo-bg text-rojo-fg", RECHAZADO: "bg-rojo-bg text-rojo-fg", LIBERADO: "bg-verde-bg text-verde-fg", PENDIENTE: "bg-slate-100 text-slate-600",
};

export function nombreOrigen(o: NonNullable<CalidadResumen["hereda_de"]>) { return o.codigo_local || o.alias_id || o.lot_id; }

export function EstadoCalidad({ c, grande = false }: { c: CalidadResumen; grande?: boolean }) {
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full font-bold ${ESTILO[c.estado] ?? "bg-slate-100"} ${grande ? "px-4 py-1.5 text-base" : "px-2.5 py-0.5 text-xs"}`}
      title="Estado de Calidad decidido por STK-04 (solo lectura)">
      {c.estado}{c.heredado ? " · heredado" : ""}
    </span>
  );
}

export const ETIQUETA_RIESGO = "Riesgo estimado (AI-M04) · no es estado de Calidad";
