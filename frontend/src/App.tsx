import { lazy, Suspense, useEffect } from "react"

import { Armazon } from "./componentes/comunes/Armazon"
import { capaDeConsulta } from "./navegacion/capa"
import { buscarRuta, esRutaElectoral } from "./navegacion/rutas"
import { useRuta } from "./navegacion/useRuta"
import { useSesion } from "./sesion/useSesion"
import { aplicarColorMarca } from "./tema/marca"

// MapLibre pesa: las vistas con mapa se descargan solo cuando se abren.
const VistaTerritorial = lazy(() =>
  import("./territorial/VistaTerritorial").then((m) => ({ default: m.VistaTerritorial })),
)

export function App() {
  const { sesion, elegirCampana, errorEleccion } = useSesion()
  const [ruta, navegar] = useRuta()

  // El color de marca de la campaña llegará con la configuración de campaña; mientras, el de por defecto.
  useEffect(() => {
    aplicarColorMarca(null)
  }, [])

  if (sesion.estado === "cargando") {
    return (
      <p className="pantalla-estado" role="status">
        Cargando VETA…
      </p>
    )
  }
  if (sesion.estado === "error") {
    return (
      <p className="pantalla-estado" role="alert">
        No se pudo cargar la sesión. Revisa que el servidor esté arriba y vuelve a intentar.
      </p>
    )
  }
  if (sesion.estado === "sin_sesion") {
    return (
      <p className="pantalla-estado" role="status">
        Redirigiendo al inicio de sesión…
      </p>
    )
  }
  // El mapa único ocupa toda la pantalla, como FIGMA y la CRT (guía de diseño, 3 nov). Desde el 5 nov la
  // pantalla electoral es una capa de este mapa: /electoral abre directo en «Resultados».
  const electoral = esRutaElectoral(ruta)
  if (electoral || buscarRuta(ruta)?.ruta === "/territorial") {
    // E11: «Ver en el mapa» de UI-07 abre la capa «Cobertura» (`?capa=cobertura&actor=…`) y el de UI-14, la capa
    // «Lo que se pide» (`?capa=demanda&tema=…`); el de «Mi estado», el indicador (`?indicador=…`).
    const consulta = new URLSearchParams(window.location.search)
    return (
      <Suspense
        fallback={
          <p className="pantalla-estado" role="status">
            Cargando el mapa…
          </p>
        }
      >
        <VistaTerritorial
          campanaId={sesion.datos.campana_activa?.id ?? null}
          campanaNombre={sesion.datos.campana_activa?.nombre ?? null}
          capaInicial={electoral ? "resultados" : (capaDeConsulta(consulta.get("capa")) ?? "indicadores")}
          actorCobertura={consulta.get("actor")}
          temaDemanda={consulta.get("tema")}
          indicadorInicial={consulta.get("indicador")}
          fichaInicial={consulta.get("ficha")}
          navegar={navegar}
        />
      </Suspense>
    )
  }
  return (
    <Armazon
      sesion={sesion.datos}
      ruta={ruta}
      navegar={navegar}
      elegirCampana={elegirCampana}
      errorEleccion={errorEleccion}
    />
  )
}
