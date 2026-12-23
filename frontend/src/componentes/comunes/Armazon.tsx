import { Dialog } from "radix-ui"
import { lazy, Suspense, useMemo, useState } from "react"

import { crearCliente, type Sesion } from "../../api/cliente"
import { buscarRuta } from "../../navegacion/rutas"
import { LimiteDeErrores } from "./LimiteDeErrores"
import { Marcador } from "./Marcador"
import { Navegacion } from "./Navegacion"
import { SelectorCampana } from "./SelectorCampana"

interface Props {
  sesion: Sesion
  ruta: string
  navegar: (ruta: string) => void
  elegirCampana: (id: number) => void
  errorEleccion: string | null
}

/**
 * Armazón de la SPA (E0): barra lateral grafito con la navegación (en el teléfono, menú en un diálogo),
 * barra superior con la campaña activa siempre visible (RT-05) y el área de la pantalla actual.
 * Desde E5 (sesión 4), «Hallazgos» (UI-10) y «Entregables» (UI-12) ya son pantallas; las demás, marcadores.
 * E10 (sesión 2): «Captura del discurso» (UI-11 en la SPA, decisión del 9 nov).
 * E9 (sesión 5): «Panorama general» (UI-01) con el bloque «Requiere tu atención» y los accesos directos.
 * E11 (sesión 4): «Gira y cobertura» (UI-07); sesión 5: «Dolor y demanda» (UI-14).
 * C-39: el título de la pantalla va en la barra superior (es el único `h1` de la página; las pantallas ya no
 * llevan encabezado propio) y la barra lateral se pliega en el escritorio a una franja de iconos; la
 * preferencia se recuerda en este navegador.
 * E13 (sesión 2): «Mi estado» (UI-15), datos públicos de la entidad.
 */
const Bandeja = lazy(() => import("../../hallazgos/Bandeja").then((m) => ({ default: m.Bandeja })))
const Entregables = lazy(() => import("../../entregables/Entregables").then((m) => ({ default: m.Entregables })))
const Comparador = lazy(() => import("../../territorial/Comparador").then((m) => ({ default: m.Comparador })))
const Captura = lazy(() => import("../../captura/Captura").then((m) => ({ default: m.Captura })))
const Encuestas = lazy(() => import("../../encuestas/Encuestas").then((m) => ({ default: m.Encuestas })))
const Entorno = lazy(() => import("../../entorno/Entorno").then((m) => ({ default: m.Entorno })))
const Panorama = lazy(() => import("../../panorama/Panorama").then((m) => ({ default: m.Panorama })))
const Gira = lazy(() => import("../../gira/Gira").then((m) => ({ default: m.Gira })))
const Demanda = lazy(() => import("../../demanda/Demanda").then((m) => ({ default: m.Demanda })))
const MiEstado = lazy(() => import("../../estado/MiEstado").then((m) => ({ default: m.MiEstado })))

function Pantalla({ ruta, sesion, navegar }: { ruta: string; sesion: Sesion; navegar: (ruta: string) => void }) {
  const api = useMemo(() => crearCliente(), [])
  const hayCampana = sesion.campana_activa !== null && sesion.campana_activa !== undefined
  // La clave reinicia la pantalla al cambiar de campaña: nada de una campaña se queda a la vista de otra (RT-05).
  const clave = sesion.campana_activa?.id ?? 0
  if (ruta === "/") return <Panorama key={clave} api={api} hayCampana={hayCampana} navegar={navegar} />
  if (ruta === "/hallazgos") return <Bandeja key={clave} api={api} hayCampana={hayCampana} navegar={navegar} />
  if (ruta === "/entregables") return <Entregables key={clave} api={api} hayCampana={hayCampana} />
  if (ruta === "/comparar") return <Comparador key={clave} api={api} />
  // E10: la captura es de hechos públicos; no depende de la campaña activa.
  if (ruta === "/captura") return <Captura api={api} navegar={navegar} />
  // E8 (sesión 7): encuestas de terceros y entorno político; el candidato de la campaña es el actor por omisión.
  if (ruta === "/encuestas") return <Encuestas api={api} />
  if (ruta === "/entorno") return <Entorno key={clave} api={api} campanaId={sesion.campana_activa?.id ?? null} candidato={sesion.campana_activa?.candidato ?? null} navegar={navegar} />
  // E11 (sesión 4): cobertura de la campaña activa; el candidato es el actor por omisión.
  if (ruta === "/gira")
    return <Gira key={clave} api={api} hayCampana={hayCampana} candidato={sesion.campana_activa?.candidato ?? null} navegar={navegar} />
  // E11 (sesión 5): la demanda es pública; con campaña activa trae además su cruce con indicadores.
  if (ruta === "/demanda") return <Demanda key={clave} api={api} campanaId={sesion.campana_activa?.id ?? null} navegar={navegar} />
  // E13: datos públicos de la entidad; la clave la reinicia si la campaña nueva es de otro estado.
  if (ruta === "/estado") return <MiEstado key={sesion.campana_activa?.cve_ent ?? ""} api={api} navegar={navegar} />
  return null
}

const CON_PANTALLA = new Set(["/", "/hallazgos", "/entregables", "/comparar", "/captura", "/encuestas", "/entorno", "/gira", "/demanda", "/estado"])

/** Preferencia de la barra lateral en este navegador; si el almacenamiento no está disponible, no se recuerda. */
const CLAVE_LATERAL = "veta.lateral"
function leerLateralPlegada(): boolean {
  try {
    return window.localStorage.getItem(CLAVE_LATERAL) === "plegada"
  } catch {
    return false
  }
}
function guardarLateralPlegada(plegada: boolean) {
  try {
    window.localStorage.setItem(CLAVE_LATERAL, plegada ? "plegada" : "completa")
  } catch {
    // Sin almacenamiento (modo privado): la barra funciona igual, solo no se recuerda.
  }
}

export function Armazon({ sesion, ruta, navegar, elegirCampana, errorEleccion }: Props) {
  const [menuAbierto, setMenuAbierto] = useState(false)
  const [plegada, setPlegada] = useState(leerLateralPlegada)
  const actual = buscarRuta(ruta)
  const alternarLateral = () => {
    guardarLateralPlegada(!plegada)
    setPlegada(!plegada)
  }
  const irA = (destino: string) => {
    setMenuAbierto(false)
    navegar(destino)
  }

  return (
    <div className="armazon" data-lateral={plegada ? "plegada" : "completa"}>
      <aside className="lateral" id="barra-lateral">
        <Marca />
        <Navegacion actual={actual?.ruta ?? null} navegar={irA} conAyuda={plegada} />
        <p className="lateral-pie">Uso interno · {sesion.usuario.nombre_usuario}</p>
      </aside>

      <div className="principal">
        <header className="superior">
          <Dialog.Root open={menuAbierto} onOpenChange={setMenuAbierto}>
            <Dialog.Trigger className="boton-menu" aria-label="Abrir menú">
              <span aria-hidden="true">☰</span>
            </Dialog.Trigger>
            <Dialog.Portal>
              <Dialog.Overlay className="menu-fondo" />
              <Dialog.Content className="menu-movil" aria-describedby={undefined}>
                <Dialog.Title className="sr-only">Menú</Dialog.Title>
                <Marca />
                <Navegacion actual={actual?.ruta ?? null} navegar={irA} />
                <Dialog.Close className="boton-cerrar">Cerrar menú</Dialog.Close>
              </Dialog.Content>
            </Dialog.Portal>
          </Dialog.Root>
          <button
            type="button"
            className="boton-lateral"
            aria-label="Barra de navegación"
            aria-expanded={!plegada}
            aria-controls="barra-lateral"
            title={plegada ? "Desplegar la barra de navegación" : "Plegar la barra de navegación"}
            onClick={alternarLateral}
          >
            <svg
              aria-hidden="true"
              focusable="false"
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.8"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M4 5h16v14H4zM9 5v14" />
            </svg>
          </button>
          <h1 className="superior-titulo">{actual ? actual.titulo : "Página no encontrada"}</h1>
          <span className="marca-corta" aria-hidden="true">
            veta<b>.</b>
          </span>
          <SelectorCampana sesion={sesion} elegir={elegirCampana} />
        </header>

        {errorEleccion && (
          <p className="aviso aviso-critico" role="alert">
            <span aria-hidden="true">✕</span> {errorEleccion}
          </p>
        )}
        {!sesion.campana_activa && (
          <p className="aviso aviso-ambar" role="status">
            <span aria-hidden="true">●</span> Elige una campaña activa para ver sus datos privados.
          </p>
        )}

        <main className="contenido" id="contenido">
          {actual && CON_PANTALLA.has(actual.ruta) ? (
            <LimiteDeErrores key={actual.ruta}>
              <Suspense
                fallback={
                  <p className="texto-2" role="status">
                    Cargando…
                  </p>
                }
              >
                <Pantalla ruta={actual.ruta} sesion={sesion} navegar={navegar} />
              </Suspense>
            </LimiteDeErrores>
          ) : actual ? (
            <Marcador etapa={actual.etapa} />
          ) : (
            <section aria-label="Página no encontrada">
              <p className="texto-2">La dirección no corresponde a ninguna pantalla de VETA.</p>
            </section>
          )}
        </main>
      </div>
    </div>
  )
}

function Marca() {
  return (
    <div className="marca">
      <span className="marca-texto">
        veta<b>.</b>
      </span>
      <span className="marca-lema">INTELIGENCIA CON RAÍZ</span>
    </div>
  )
}

