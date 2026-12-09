// Cliente mínimo de la API. El token JWT se guarda en sessionStorage.
export type Rol = "gerencia" | "calidad" | "planta" | "data_steward";
export interface Sesion { token: string; usuario: string; rol: Rol; nombre: string }

const BASE = import.meta.env.VITE_API_URL || "/api";

export function leerSesion(): Sesion | null {
  try {
    const s = sessionStorage.getItem("sesion");
    return s ? (JSON.parse(s) as Sesion) : null;
  } catch {
    return null;
  }
}
export function guardarSesion(s: Sesion | null) {
  try {
    if (s) sessionStorage.setItem("sesion", JSON.stringify(s));
    else sessionStorage.removeItem("sesion");
  } catch {
    /* sin almacenamiento: la sesión dura solo en memoria */
  }
}

export async function api<T>(ruta: string, opts: RequestInit = {}): Promise<T> {
  const s = leerSesion();
  const r = await fetch(BASE + ruta, {
    ...opts,
    headers: { ...(opts.body instanceof FormData ? {} : { "Content-Type": "application/json" }), ...(s ? { Authorization: `Bearer ${s.token}` } : {}), ...opts.headers },
  });
  if (r.status === 401 && s) {
    guardarSesion(null);
    location.href = "/";
  }
  if (!r.ok) {
    const d = await r.json().catch(() => ({}));
    throw new Error(d.detail || `Error ${r.status}`);
  }
  return r.json();
}

export const pct = (x: number, d = 1) => `${x.toFixed(d).replace(".", ",")} %`;
// Las horas llegan en UTC (con zona); se muestran siempre en hora de Lima.
export const fecha = (s: string) =>
  new Date(s).toLocaleString("es-PE", { timeZone: "America/Lima", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
// El lot_id real es un ULID de 32 caracteres; en pantalla se muestra el alias legible y el lot_id queda en el tooltip.
export const etiqueta = (x: { lot_id: string; alias_id?: string | null }) => x.alias_id || x.lot_id;
