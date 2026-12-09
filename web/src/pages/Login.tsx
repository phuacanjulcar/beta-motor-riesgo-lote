import { FormEvent, useState } from "react";
import { api, Sesion } from "../api";
import AvisoSintetico from "../components/AvisoSintetico";

export default function Login({ onLogin }: { onLogin: (s: Sesion) => void }) {
  const [usuario, setUsuario] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [cargando, setCargando] = useState(false);

  async function enviar(e: FormEvent) {
    e.preventDefault();
    setError("");
    setCargando(true);
    try {
      onLogin(await api<Sesion>("/login", { method: "POST", body: JSON.stringify({ usuario, password }) }));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setCargando(false);
    }
  }

  return (
    <div className="grid min-h-screen place-items-center bg-gradient-to-br from-hoja-50 to-hoja-100 px-4">
      <form onSubmit={enviar} className="tarjeta w-full max-w-sm space-y-4 p-6">
        <div className="flex items-center gap-3">
          <span className="grid h-11 w-11 place-items-center rounded-full bg-arandano-700 text-lg font-black text-white">B</span>
          <div>
            <h1 className="text-lg font-bold text-tinta">Motor de riesgo del lote</h1>
            <p className="text-xs text-slate-500">Complejo Agroindustrial Beta · Demo académica</p>
          </div>
        </div>
        <label className="block space-y-1">
          <span className="etiqueta">Usuario</span>
          <input className="campo w-full" value={usuario} onChange={(e) => setUsuario(e.target.value)} autoComplete="username" placeholder="gerencia, calidad, planta o datasteward" />
        </label>
        <label className="block space-y-1">
          <span className="etiqueta">Contraseña</span>
          <input className="campo w-full" type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />
        </label>
        {error && <p className="rounded-lg bg-rojo-bg px-3 py-2 text-sm text-rojo-fg">{error}</p>}
        <button className="btn-primario w-full" disabled={cargando || !usuario || !password}>
          {cargando ? "Ingresando…" : "Ingresar"}
        </button>
        <AvisoSintetico />
      </form>
    </div>
  );
}
