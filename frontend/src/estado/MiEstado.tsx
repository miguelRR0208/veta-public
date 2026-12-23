import "@fontsource/dm-mono/400.css"
import "@fontsource/dm-mono/500.css"
import "./estado.css"

import { useCallback, useEffect, useMemo, useRef, useState } from "react"

import { type Api, temaConDatos, useIndice, useMapaPoblacion, useSecciones } from "./datos"
import { Indice, useSeccionVisible } from "./Indice"
import { Portada } from "./Portada"
import { Tema } from "./Tema"
import { ContextoTema, NOMBRE_MODO, useTemaEstado } from "./tema"

const MARGEN_DE_CARGA = "250px"

const sinMovimiento = () => typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches

/** El tema al que pertenece un ancla: `seguridad`, `seguridad-st1` o `seguridad-victimas`. */
function temaDeAncla(ancla: string, temas: readonly { clave: string }[]): string | null {
  return temas.find((t) => ancla === t.clave || ancla.startsWith(`${t.clave}-`))?.clave ?? null
}

/**
 * «Mi estado» (UI-15, RF-M1-15): la entidad en cifras, tema por tema. Datos públicos: no dependen de la
 * campaña activa. Al entrar pide el índice (estructura y titulares) y el minimapa; cada tema pide su sección
 * solo cuando está abierto y por entrar en pantalla. Solo el primer tema abre desplegado; un ancla
 * (`/estado#finanzas`) abre y carga ese tema primero.
 */
export function MiEstado({ api, navegar }: { api: Api; navegar?: (ruta: string) => void }) {
  const indice = useIndice(api)
  const datos = indice.estado === "listo" ? indice.datos : null
  const temas = useMemo(() => datos?.temas ?? [], [datos])
  const mapa = useMapaPoblacion(api, datos?.indicador_poblacion ?? null)
  const secciones = useSecciones(api)
  const { pedir } = secciones
  const { modo, tema: temaVisual, alternar: alternarTema } = useTemaEstado()

  const [abiertos, setAbiertos] = useState<ReadonlySet<string> | null>(null)
  const inicial = useMemo(() => {
    const deAncla = temaDeAncla(decodeURIComponent(window.location.hash.slice(1)), temas)
    const primero = deAncla ?? temas[0]?.clave
    return new Set(primero ? [primero] : [])
  }, [temas])
  const abiertosAhora = abiertos ?? inicial
  const visible = useSeccionVisible(temas, abiertosAhora)

  // Carga diferida: un solo observador para toda la página; un tema cerrado o sin datos no pide nada.
  const cerca = useRef(new Set<string>())
  const estado = useRef({ abiertos: abiertosAhora, temas })
  useEffect(() => {
    estado.current = { abiertos: abiertosAhora, temas }
    for (const clave of cerca.current) {
      const tema = temas.find((t) => t.clave === clave)
      if (tema && abiertosAhora.has(clave) && temaConDatos(tema)) pedir(clave)
    }
  }, [abiertosAhora, temas, pedir])

  const observador = useRef<IntersectionObserver | null>(null)
  const elementos = useRef(new Set<HTMLElement>())
  useEffect(() => {
    const alCruzar = (clave: string, dentro: boolean) => {
      if (!dentro) return void cerca.current.delete(clave)
      cerca.current.add(clave)
      const tema = estado.current.temas.find((t) => t.clave === clave)
      if (tema && estado.current.abiertos.has(clave) && temaConDatos(tema)) pedir(clave)
    }
    if (typeof IntersectionObserver === "undefined") {
      // Sin observador (navegadores muy viejos, pruebas): todo cuenta como cercano.
      for (const el of elementos.current) alCruzar(el.dataset.tema ?? "", true)
      return
    }
    const o = new IntersectionObserver(
      (entradas) => entradas.forEach((e) => alCruzar((e.target as HTMLElement).dataset.tema ?? "", e.isIntersecting)),
      { rootMargin: MARGEN_DE_CARGA },
    )
    observador.current = o
    for (const el of elementos.current) o.observe(el)
    return () => {
      o.disconnect()
      observador.current = null
    }
  }, [pedir, temas])
  const observar = useCallback((el: HTMLElement | null) => {
    if (!el || elementos.current.has(el)) return
    elementos.current.add(el)
    if (observador.current) observador.current.observe(el)
    else if (typeof IntersectionObserver === "undefined") cerca.current.add(el.dataset.tema ?? "")
  }, [])

  const alternar = (clave: string) =>
    setAbiertos((previos) => {
      const nuevos = new Set(previos ?? inicial)
      if (nuevos.has(clave)) nuevos.delete(clave)
      else nuevos.add(clave)
      return nuevos
    })

  // Ir a un ancla: abre su tema (si hace falta) y desplaza cuando el destino ya está en la página.
  // El destino inicial es el ancla de la dirección; cada clic en el índice crea un destino nuevo.
  const [destino, setDestino] = useState<{ ancla: string } | null>(() => {
    const ancla = decodeURIComponent(window.location.hash.slice(1))
    return ancla ? { ancla } : null
  })
  const irA = useCallback(
    (ancla: string) => {
      const tema = temaDeAncla(ancla, temas)
      if (tema) setAbiertos((previos) => new Set([...(previos ?? inicial), tema]))
      window.history.replaceState(null, "", `#${ancla}`)
      setDestino({ ancla })
    },
    [temas, inicial],
  )
  const hayTemas = temas.length > 0
  useEffect(() => {
    if (destino === null || !hayTemas) return
    document.getElementById(destino.ancla)?.scrollIntoView({ behavior: sinMovimiento() ? "auto" : "smooth", block: "start" })
  }, [destino, hayTemas])

  if (indice.estado === "cargando")
    return (
      <section className="mi-estado" data-tema={temaVisual}>
        <p className="est-estado" role="status">
          Cargando Mi estado…
        </p>
      </section>
    )
  if (!datos)
    return (
      <section className="mi-estado" data-tema={temaVisual}>
        <p className="est-estado" role="alert">
          No se pudo cargar Mi estado. Revisa que el catálogo territorial y los indicadores estén cargados y vuelve a intentar.
        </p>
      </section>
    )

  return (
    <section className="mi-estado" data-tema={temaVisual}>
      <div className="est-cabecera">
        <span>Datos públicos · no dependen de la campaña</span>
        {/* El modo oscuro vive solo en esta pantalla: su botón va aquí, no en la barra superior. */}
        <button type="button" className="est-btn est-btn-modo" onClick={alternarTema}>
          Tema: {NOMBRE_MODO[modo]}
        </button>
      </div>
      <Indice temas={datos.temas} temaActivo={visible.tema} subtemaActivo={visible.subtema} irA={irA} />
      <div className="est-cuerpo">
        <Portada indice={datos} mapa={mapa} />
        <ContextoTema value={temaVisual}>
          {datos.temas.map((tema) => (
            <Tema
              key={tema.clave}
              tema={tema}
              abierto={abiertosAhora.has(tema.clave)}
              alternar={() => alternar(tema.clave)}
              seccion={secciones.de(tema.clave)}
              reintentar={() => pedir(tema.clave, true)}
              observar={observar}
              api={api}
              navegar={navegar}
            />
          ))}
        </ContextoTema>
        <footer className="est-pie-pagina">
          VETA · Mi estado · cifras agregadas de fuentes públicas, sin datos de personas · no es una encuesta propia
        </footer>
      </div>
    </section>
  )
}
