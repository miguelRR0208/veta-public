import { type MouseEvent, useEffect, useState } from "react"

import type { TemaIndice } from "./datos"
import { Icono } from "./iconos"

interface Props {
  temas: TemaIndice[]
  temaActivo: string | null
  subtemaActivo: string | null
  irA: (ancla: string) => void
}

/**
 * Índice fijo de dos niveles: temas (franja grafito) y subtemas del tema activo (franja clara, opción C del
 * 14 nov). Se puede ocultar; plegado dice «Tema › Subtema».
 */
export function Indice({ temas, temaActivo, subtemaActivo, irA }: Props) {
  const [plegado, setPlegado] = useState(false)
  const activo = temas.find((t) => t.clave === temaActivo) ?? null
  const subtema = activo?.subtemas.find((st) => st.clave === subtemaActivo) ?? null
  // En la portada todavía no hay tema activo: la segunda fila muestra los subtemas del primero, para que el
  // índice no cambie de alto (y empuje la página) al entrar al primer tema.
  const mostrado = activo ?? temas[0] ?? null
  const ir = (ancla: string) => (e: MouseEvent<HTMLAnchorElement>) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return
    e.preventDefault()
    irA(ancla)
  }
  return (
    <div className={`est-indice${plegado ? " plegado" : ""}${mostrado ? ` t-${mostrado.clave}` : ""}`}>
      <div className="est-i-fila">
        <nav id="est-indice-temas" aria-label="Temas de Mi estado" hidden={plegado}>
          {temas.map((t) => (
            <a
              key={t.clave}
              href={`#${t.clave}`}
              className={`t-${t.clave}${t.clave === temaActivo ? " activa" : ""}`}
              aria-current={t.clave === temaActivo ? "true" : undefined}
              onClick={ir(t.clave)}
            >
              <i aria-hidden="true" />
              {t.titulo}
            </a>
          ))}
        </nav>
        {plegado && (
          <span className="est-i-actual">
            {activo ? (
              <>
                <b>{activo.titulo}</b>
                {subtema ? ` › ${subtema.titulo}` : ""}
              </>
            ) : (
              "Secciones de Mi estado"
            )}
          </span>
        )}
        <button
          type="button"
          className="est-btn-plegar"
          aria-expanded={!plegado}
          aria-controls="est-indice-temas est-indice-subtemas"
          onClick={() => setPlegado((p) => !p)}
        >
          <span>{plegado ? "Secciones" : "Ocultar"}</span>
          <Icono nombre={plegado ? "abajo" : "arriba"} />
        </button>
      </div>
      <nav id="est-indice-subtemas" className="est-i-sub" aria-label="Subtemas del tema activo" hidden={plegado || !mostrado}>
        {mostrado?.subtemas.map((st) => (
          <a
            key={st.clave}
            href={`#${st.clave}`}
            className={st.clave === subtemaActivo ? "activa" : undefined}
            aria-current={st.clave === subtemaActivo ? "true" : undefined}
            onClick={ir(st.clave)}
          >
            {st.titulo}
          </a>
        ))}
      </nav>
    </div>
  )
}

/**
 * Tema y subtema que cruzan la línea de lectura (35 % de la pantalla). Lee posiciones en
 * `requestAnimationFrame`, a lo más una vez por cuadro.
 */
export function useSeccionVisible(temas: TemaIndice[], abiertos: ReadonlySet<string>): { tema: string | null; subtema: string | null } {
  const [visible, setVisible] = useState<{ tema: string | null; subtema: string | null }>({ tema: null, subtema: null })
  useEffect(() => {
    let cuadro = 0
    const medir = () => {
      cuadro = 0
      const linea = window.innerHeight * 0.35
      const arriba = (id: string) => document.getElementById(id)?.getBoundingClientRect().top ?? Number.POSITIVE_INFINITY
      const tema = [...temas].reverse().find((t) => arriba(t.clave) <= linea) ?? null
      const subtema = tema && abiertos.has(tema.clave) ? ([...tema.subtemas].reverse().find((st) => arriba(st.clave) <= linea) ?? null) : null
      setVisible((v) =>
        v.tema === (tema?.clave ?? null) && v.subtema === (subtema?.clave ?? null)
          ? v
          : { tema: tema?.clave ?? null, subtema: subtema?.clave ?? null },
      )
    }
    const pedir = () => {
      if (cuadro === 0) cuadro = window.requestAnimationFrame(medir)
    }
    pedir()
    window.addEventListener("scroll", pedir, { passive: true })
    window.addEventListener("resize", pedir)
    return () => {
      window.removeEventListener("scroll", pedir)
      window.removeEventListener("resize", pedir)
      if (cuadro !== 0) window.cancelAnimationFrame(cuadro)
    }
  }, [temas, abiertos])
  return visible
}
