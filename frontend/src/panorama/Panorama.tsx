/**
 * UI-01 «Panorama general» (E9, sesión 5; rediseño C-50). Responde «¿qué necesita tu atención hoy?»: una franja de
 * tres cifras (hallazgos en borrador, hallazgos por caducar, alertas de la semana), dos columnas con el detalle
 * («Por caducar» y «Lo que se disparó esta semana»), el bloque «Notas de la semana» (C-38: conteo automático de
 * notas de la última semana cerrada, sin captura y sin depender de la campaña) y los accesos directos como
 * mosaicos. «Dónde mirar» y «Datos» quedan para la reestructuración final. Las alertas son señales de quien
 * publica, no opinión (R10).
 *
 * Dic 2026: el **Tablero** (datos públicos en gráficas: un municipio, comparar o los 58 por indicador) va antes de
 * los accesos directos. No depende de la campaña y se carga aparte, con ECharts, solo al llegar a él.
 */
import { lazy, type ReactNode, Suspense, useMemo } from "react"

import type { crearCliente } from "../api/cliente"
import { plural } from "../discurso/Piezas"
import { nombreEn, useAlertas, useCatalogo } from "../entorno/conversacion"
import { textoAlerta } from "../entorno/General"
import { textoRotulo, textoSemana, useVolumen } from "../entorno/notas"
import { type HallazgoResumen, useBandeja } from "../hallazgos/datos"
import { formatearFecha } from "../territorial/formato"
import "./panorama.css"

const Tablero = lazy(() => import("../tablero/Tablero").then((m) => ({ default: m.Tablero })))

type Api = ReturnType<typeof crearCliente>

const TOPE = 5
const TOPE_CADUCAN = 3
const DIAS_POR_CADUCAR = 7
const RUTA_ALERTAS = "/entorno?vista=conversacion&seccion=alertas"

/** Trazos de los íconos de la navegación principal (24×24, decorativos). */
const ICONOS = {
  mapa: "M12 21s-6-5.6-6-10a6 6 0 1 1 12 0c0 4.4-6 10-6 10zM12 9a2 2 0 1 1 0 4 2 2 0 0 1 0-4z",
  entorno: "M9 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM3 20a6 6 0 0 1 12 0M16 5a3 3 0 0 1 0 6M18 14a6 6 0 0 1 3 6",
  encuestas: "M5 20V11M10 20V5M15 20v-7M20 20V8M3 20h18",
} as const

/** Hallazgos en borrador que caducan dentro de `dias` días (los ya caducados no entran: la bandeja los aparta). */
export function porCaducar(hallazgos: readonly HallazgoResumen[], hoy: Date, dias = DIAS_POR_CADUCAR): HallazgoResumen[] {
  const limite = new Date(hoy.getTime() + dias * 86_400_000).toISOString().slice(0, 10)
  const desde = hoy.toISOString().slice(0, 10)
  return hallazgos
    .filter((h) => !h.caducado && h.caducidad !== null && h.caducidad >= desde && h.caducidad <= limite)
    .sort((a, b) => (a.caducidad ?? "").localeCompare(b.caducidad ?? ""))
}

/** Días enteros entre hoy y la fecha de caducidad (AAAA-MM-DD). */
function diasPara(caducidad: string, hoy: Date): number {
  const meta = Date.parse(`${caducidad.slice(0, 10)}T00:00:00Z`)
  const base = Date.parse(`${hoy.toISOString().slice(0, 10)}T00:00:00Z`)
  return Math.round((meta - base) / 86_400_000)
}

function textoPlazo(dias: number): string {
  if (dias <= 0) return "Caduca hoy"
  if (dias === 1) return "Caduca mañana"
  return `Caduca en ${dias} días`
}

function Flecha() {
  return (
    <svg
      className="pan-flecha"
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
      <path d="M5 12h14M13 6l6 6-6 6" />
    </svg>
  )
}

function Enlace({ ruta, navegar, className, children }: { ruta: string; navegar: (ruta: string) => void; className: string; children: ReactNode }) {
  return (
    <a
      className={className}
      href={ruta}
      onClick={(e) => {
        e.preventDefault()
        navegar(ruta)
      }}
    >
      {children}
    </a>
  )
}

function Cifra({
  ruta,
  navegar,
  valor,
  rotulo,
  estado,
}: {
  ruta: string
  navegar: (ruta: string) => void
  valor: number | null
  rotulo: string
  estado: "listo" | "cargando" | "error"
}) {
  return (
    <Enlace ruta={ruta} navegar={navegar} className="pan-cifra">
      <span className="pan-cifra-texto">
        <span className="pan-cifra-num">{valor !== null ? new Intl.NumberFormat("es-MX").format(valor) : estado === "error" ? "?" : "…"}</span>{" "}
        <span className="pan-cifra-rotulo">{rotulo}</span>
      </span>
      <Flecha />
    </Enlace>
  )
}

function Mosaico({ ruta, titulo, texto, icono, navegar }: { ruta: string; titulo: string; texto: string; icono: string; navegar: (ruta: string) => void }) {
  return (
    <Enlace ruta={ruta} navegar={navegar} className="pan-mosaico">
      <svg
        className="pan-icono"
        aria-hidden="true"
        focusable="false"
        width="24"
        height="24"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d={icono} />
      </svg>
      <span className="pan-mosaico-titulo">{titulo}</span>
      <span className="pan-mosaico-texto">{texto}</span>
    </Enlace>
  )
}

export function Panorama({ api, hayCampana, navegar }: { api: Api; hayCampana: boolean; navegar: (ruta: string) => void }) {
  const leido = useMemo(() => new Date(), [])
  const alertas = useAlertas(api, hayCampana)
  const bandeja = useBandeja(api, hayCampana ? { estado: "borrador", caducados: false } : null, 0)
  const volumen = useVolumen(api, true)
  const catalogoLectura = useCatalogo(api)
  const catalogo = catalogoLectura.estado === "listo" ? catalogoLectura.datos : null
  const nombre = (k: string) => nombreEn(catalogo?.actores, k)
  const tema = (k: string) => nombreEn(catalogo?.temas, k)
  const municipio = (cv: string) => catalogo?.municipios.find((m) => m.cvegeo === cv)?.nombre ?? cv
  const hora = leido.toLocaleTimeString("es-MX", { hour: "2-digit", minute: "2-digit" })

  const pronto = bandeja?.estado === "listo" ? porCaducar(bandeja.datos.hallazgos, leido) : null
  const nBorrador = bandeja?.estado === "listo" ? bandeja.datos.conteos.borrador : null
  const nAlertas = alertas?.estado === "listo" ? alertas.datos.alertas.length : null

  return (
    <section className="pan" aria-label="Panorama general">
      <h2 className="pan-titulo">¿Qué necesita tu atención hoy?</h2>
      {!hayCampana ? (
        <p className="aviso aviso-ambar pan-aviso">Elige una campaña activa para ver sus hallazgos y alertas.</p>
      ) : (
        <>
          <div className="pan-franja">
            <Cifra
              ruta="/hallazgos"
              navegar={navegar}
              valor={nBorrador}
              rotulo={nBorrador === 1 ? "hallazgo en borrador" : "hallazgos en borrador"}
              estado={bandeja?.estado ?? "cargando"}
            />
            <Cifra
              ruta="/hallazgos"
              navegar={navegar}
              valor={pronto ? pronto.length : null}
              rotulo={pronto?.length === 1 ? `caduca en ${DIAS_POR_CADUCAR} días` : `caducan en ${DIAS_POR_CADUCAR} días`}
              estado={bandeja?.estado ?? "cargando"}
            />
            <Cifra
              ruta={RUTA_ALERTAS}
              navegar={navegar}
              valor={nAlertas}
              rotulo={nAlertas === 1 ? "alerta esta semana" : "alertas esta semana"}
              estado={alertas?.estado ?? "cargando"}
            />
          </div>

          <div className="pan-columnas">
            <section className="pan-columna" aria-labelledby="pan-caducar">
              <h3 id="pan-caducar">Por caducar</h3>
              <p className="pan-sub">Hallazgos en borrador que vencen en los próximos {DIAS_POR_CADUCAR} días.</p>
              {bandeja?.estado === "listo" && pronto ? (
                pronto.length === 0 ? (
                  <p className="pan-vacio">Nada caduca esta semana. Los hallazgos en borrador tienen tiempo.</p>
                ) : (
                  <ul className="pan-lista">
                    {pronto.slice(0, TOPE_CADUCAN).map((h) => {
                      const dias = diasPara(h.caducidad ?? "", leido)
                      return (
                        <li key={h.hallazgo_id} className="pan-fila">
                          <p className="pan-plazo">
                            <span className="pan-chip" data-urgente={dias <= 1 ? "si" : "no"}>
                              {textoPlazo(dias)}
                            </span>
                            <span className="pan-fecha">{formatearFecha(h.caducidad)}</span>
                          </p>
                          <p className="pan-oracion">{h.oracion}</p>
                        </li>
                      )
                    })}
                  </ul>
                )
              ) : bandeja?.estado === "error" ? (
                <p className="aviso aviso-critico pan-aviso">No se pudo leer la bandeja de hallazgos.</p>
              ) : (
                <p className="pan-vacio" role="status">
                  Leyendo los hallazgos…
                </p>
              )}
              {pronto && pronto.length > TOPE_CADUCAN && <p className="pan-mas">Y {pronto.length - TOPE_CADUCAN} más en la bandeja.</p>}
              <Enlace ruta="/hallazgos" navegar={navegar} className="pan-accion">
                Revisar en la bandeja
                <Flecha />
              </Enlace>
            </section>

            <section className="pan-columna" aria-labelledby="pan-alertas">
              <h3 id="pan-alertas">Lo que se disparó esta semana</h3>
              {alertas?.estado === "listo" ? (
                <>
                  <p className="pan-sub">
                    Semana del {formatearFecha(alertas.datos.semana)} al {formatearFecha(alertas.datos.fin)}, la última cerrada.
                  </p>
                  {alertas.datos.alertas.length === 0 ? (
                    <p className="pan-vacio">Ninguna señal rebasó su umbral esta semana.</p>
                  ) : (
                    <ul className="pan-lista">
                      {alertas.datos.alertas.slice(0, TOPE).map((a, i) => (
                        <li key={`${a.dimension}-${a.sujeto}-${a.cvegeo ?? ""}-${i}`} className="pan-fila pan-fila-alerta">
                          {textoAlerta(a, nombre, tema, municipio)}
                        </li>
                      ))}
                    </ul>
                  )}
                  {alertas.datos.alertas.length > TOPE && <p className="pan-mas">Y {alertas.datos.alertas.length - TOPE} más.</p>}
                  <p className="pan-nota">
                    {plural(alertas.datos.coordinadas.length, "señal", "señales")} de posible actividad coordinada, solo para revisión.
                  </p>
                  <p className="pan-nota">{alertas.datos.aviso}</p>
                </>
              ) : alertas?.estado === "error" ? (
                <p className="aviso aviso-critico pan-aviso">No se pudieron leer las alertas.</p>
              ) : (
                <p className="pan-vacio" role="status">
                  Leyendo las alertas…
                </p>
              )}
              <Enlace ruta={RUTA_ALERTAS} navegar={navegar} className="pan-accion">
                Ver todas las alertas
                <Flecha />
              </Enlace>
            </section>
          </div>
        </>
      )}

      {volumen?.estado === "listo" && (
        <section className="pan-columna pan-notas" aria-labelledby="pan-notas">
          <h3 id="pan-notas">Notas de la semana</h3>
          <p>{textoSemana(volumen.datos)}</p>
          <p className="pan-nota" role="note">
            {textoRotulo(volumen.datos)}
          </p>
          <Enlace ruta="/entorno?vista=conversacion&seccion=volumen" navegar={navegar} className="pan-accion">
            Ver el volumen de notas
            <Flecha />
          </Enlace>
        </section>
      )}
      {volumen?.estado === "error" && <p className="pan-nota">No se pudo leer el conteo de notas de la semana.</p>}

      <Suspense
        fallback={
          <p className="pan-vacio" role="status">
            Preparando el tablero…
          </p>
        }
      >
        <Tablero api={api} />
      </Suspense>

      <h2 className="pan-titulo">Ir a</h2>
      <nav aria-label="Accesos directos" className="pan-mosaicos">
        <Mosaico ruta="/territorial" titulo="Mapa territorial" texto="Datos de cada municipio y su fuerza electoral." icono={ICONOS.mapa} navegar={navegar} />
        <Mosaico ruta="/entorno" titulo="Entorno político" texto="Qué se dice de cada actor y qué temas se disputan." icono={ICONOS.entorno} navegar={navegar} />
        <Mosaico ruta="/encuestas" titulo="Encuestas" texto="Quién va arriba en cada casa y cómo cambia." icono={ICONOS.encuestas} navegar={navegar} />
      </nav>
      <p className="pantalla-nota">Actualizado a las {hora}.</p>
    </section>
  )
}
