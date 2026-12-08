const ESTILO: Record<string, string> = {
  VERDE: "bg-verde-bg text-verde-fg",
  AMARILLO: "bg-ambar-bg text-ambar-fg",
  ROJO: "bg-rojo-bg text-rojo-fg",
};
const PUNTO: Record<string, string> = { VERDE: "bg-verde-dot", AMARILLO: "bg-ambar-dot", ROJO: "bg-rojo-dot" };

// El semáforo siempre lleva texto, no depende solo del color.
export default function Semaforo({ valor, grande = false }: { valor: string; grande?: boolean }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full font-bold ${ESTILO[valor] ?? "bg-slate-100"} ${
        grande ? "px-4 py-1.5 text-base" : "px-2.5 py-0.5 text-xs"
      }`}
    >
      <span className={`inline-block rounded-full ${PUNTO[valor]} ${grande ? "h-3 w-3" : "h-2 w-2"}`} />
      {valor}
    </span>
  );
}
