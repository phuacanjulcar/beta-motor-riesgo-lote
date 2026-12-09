import { useState } from "react";
import { Navigate, NavLink, Route, Routes } from "react-router-dom";
import { guardarSesion, leerSesion, Sesion } from "./api";
import Login from "./pages/Login";
import Panel from "./pages/Panel";
import Lotes from "./pages/Lotes";
import Detalle from "./pages/Detalle";
import Modelo from "./pages/Modelo";
import MapaEtapas from "./pages/MapaEtapas";
import MapaPeru from "./pages/MapaPeru";
import Alertas from "./pages/Alertas";
import Importar from "./pages/Importar";
import CalidadDato from "./pages/CalidadDato";
import CadenaFrio from "./pages/CadenaFrio";
import EstadoCalidadPagina from "./pages/EstadoCalidad";
import Brechas from "./pages/Brechas";
import Correspondencias from "./pages/Correspondencias";
import MermaRechazo from "./pages/MermaRechazo";

const TODOS = ["gerencia", "calidad", "planta", "data_steward"];
const MENU = [
  { a: "/panel", t: "Panel", roles: ["gerencia"] },
  { a: "/importar", t: "Importar", roles: ["data_steward"] },
  { a: "/correspondencias", t: "Correspondencias", roles: ["data_steward"] },
  { a: "/cadena-de-frio", t: "Cadena de frío", roles: TODOS },
  { a: "/brechas", t: "Brechas", roles: TODOS },
  { a: "/merma-rechazo", t: "Merma y rechazo", roles: TODOS },
  { a: "/estado-calidad", t: "Estado de Calidad", roles: TODOS },
  { a: "/calidad-del-dato", t: "Calidad del dato", roles: TODOS },
  { a: "/lotes", t: "Lotes", roles: TODOS },
  { a: "/alertas", t: "Alertas", roles: TODOS },
  { a: "/etapas", t: "Etapas", roles: TODOS },
  { a: "/mapa", t: "Mapa", roles: TODOS },
  { a: "/modelo", t: "Sobre el modelo", roles: TODOS },
];

export default function App() {
  const [sesion, setSesion] = useState<Sesion | null>(leerSesion());

  if (!sesion)
    return (
      <Login
        onLogin={(s) => {
          guardarSesion(s);
          setSesion(s);
        }}
      />
    );

  const inicio = sesion.rol === "gerencia" ? "/panel" : sesion.rol === "calidad" ? "/alertas" : sesion.rol === "data_steward" ? "/importar" : "/lotes";
  return (
    <div className="flex min-h-screen flex-col pb-14">
      <header className="sticky top-0 z-20 border-b border-hoja-100 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <div className="flex items-center gap-2">
            <span className="grid h-8 w-8 place-items-center rounded-full bg-arandano-700 text-sm font-black text-white">B</span>
            <div className="leading-tight">
              <div className="text-sm font-bold text-tinta">Riesgo del lote</div>
              <div className="text-[11px] text-slate-500">Beta · demo SI605U G03</div>
            </div>
          </div>
          <nav className="order-3 flex w-full gap-1 overflow-x-auto sm:order-none sm:w-auto">
            {MENU.filter((m) => m.roles.includes(sesion.rol)).map((m) => (
              <NavLink
                key={m.a}
                to={m.a}
                className={({ isActive }) =>
                  `whitespace-nowrap rounded-lg px-3 py-1.5 text-sm font-semibold ${
                    isActive ? "bg-hoja-100 text-hoja-800" : "text-slate-600 hover:bg-hoja-50"
                  }`
                }
              >
                {m.t}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3 text-sm">
            <span className="hidden text-slate-600 sm:inline">
              {sesion.nombre} · <strong className="capitalize">{sesion.rol.replace("_", " ")}</strong>
            </span>
            <button
              className="btn-sec px-3 py-1.5"
              onClick={() => {
                guardarSesion(null);
                setSesion(null);
              }}
            >
              Salir
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6">
        <Routes>
          <Route path="/panel" element={sesion.rol === "gerencia" ? <Panel sesion={sesion} /> : <Navigate to="/lotes" />} />
          <Route path="/importar" element={sesion.rol === "data_steward" ? <Importar /> : <Navigate to={inicio} />} />
          <Route path="/correspondencias" element={sesion.rol === "data_steward" ? <Correspondencias /> : <Navigate to={inicio} />} />
          <Route path="/cadena-de-frio" element={<CadenaFrio />} />
          <Route path="/brechas" element={<Brechas />} />
          <Route path="/merma-rechazo" element={<MermaRechazo />} />
          <Route path="/estado-calidad" element={<EstadoCalidadPagina />} />
          <Route path="/calidad-del-dato" element={<CalidadDato />} />
          <Route path="/lotes" element={<Lotes />} />
          <Route path="/lotes/:id" element={<Detalle sesion={sesion} />} />
          <Route path="/alertas" element={<Alertas sesion={sesion} />} />
          <Route path="/etapas" element={<MapaEtapas />} />
          <Route path="/mapa" element={<MapaPeru />} />
          <Route path="/modelo" element={<Modelo />} />
          <Route path="*" element={<Navigate to={inicio} />} />
        </Routes>
      </main>

      <footer className="fixed inset-x-0 bottom-0 z-20 border-t border-hoja-100 bg-tinta px-4 py-2.5 text-center text-xs font-semibold text-white sm:text-sm">
        El sistema recomienda; la liberación del lote la decide Calidad.
      </footer>
    </div>
  );
}
