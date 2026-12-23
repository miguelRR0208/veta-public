/**
 * Selector de municipio del tablero (combobox accesible): se escribe para filtrar los 58 sin acentos, se mueve
 * con las flechas, Enter elige y Escape cierra. La lista viene de `/api/tablero/municipios` (una sola lectura).
 */
import { useId, useMemo, useState } from "react"

import type { MunicipioTablero } from "./datos"

const sinAcentos = (texto: string) => texto.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase().trim()

interface Props {
  etiqueta: string
  /** La etiqueta se lee pero no se ve (cuando el contexto ya lo dice). */
  etiquetaOculta?: boolean
  municipios: MunicipioTablero[]
  /** El elegido (se muestra en la caja cuando no se escribe); `null` deja la caja vacía. */
  valor: string | null
  elegir: (cvegeo: string) => void
  excluir?: readonly string[]
  placeholder: string
  deshabilitado?: boolean
}

export function Combo({ etiqueta, etiquetaOculta = false, municipios, valor, elegir, excluir = [], placeholder, deshabilitado = false }: Props) {
  const id = useId()
  const [texto, setTexto] = useState<string | null>(null)
  const [activo, setActivo] = useState(0)
  const abierto = texto !== null
  const nombre = municipios.find((m) => m.cvegeo === valor)?.nombre ?? ""
  const opciones = useMemo(() => {
    const q = sinAcentos(texto ?? "")
    const fuera = new Set(excluir)
    return municipios.filter((m) => !fuera.has(m.cvegeo) && (q === "" || sinAcentos(m.nombre).includes(q)))
  }, [municipios, texto, excluir])

  const tomar = (m: MunicipioTablero | undefined) => {
    if (!m) return
    elegir(m.cvegeo)
    setTexto(null)
  }

  return (
    <div className="tab-combo">
      <label htmlFor={`${id}-in`} className={etiquetaOculta ? "sr-only" : "tab-lab"}>
        {etiqueta}
      </label>
      <input
        id={`${id}-in`}
        type="text"
        role="combobox"
        aria-expanded={abierto}
        aria-controls={`${id}-lista`}
        aria-autocomplete="list"
        aria-activedescendant={abierto && opciones[activo] ? `${id}-${opciones[activo].cvegeo}` : undefined}
        autoComplete="off"
        placeholder={placeholder}
        disabled={deshabilitado}
        value={texto ?? nombre}
        onFocus={() => {
          setTexto("")
          setActivo(0)
        }}
        onBlur={() => setTexto(null)}
        onChange={(e) => {
          setTexto(e.target.value)
          setActivo(0)
        }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            e.preventDefault()
            setActivo((a) => Math.min(a + 1, opciones.length - 1))
          } else if (e.key === "ArrowUp") {
            e.preventDefault()
            setActivo((a) => Math.max(a - 1, 0))
          } else if (e.key === "Enter") {
            e.preventDefault()
            tomar(opciones[activo])
            e.currentTarget.blur()
          } else if (e.key === "Escape") {
            setTexto(null)
            e.currentTarget.blur()
          }
        }}
      />
      {abierto && (
        <ul id={`${id}-lista`} role="listbox" aria-label={etiqueta}>
          {opciones.length === 0 && <li className="tab-combo-vacio">Ningún municipio coincide.</li>}
          {opciones.map((m, i) => (
            <li
              key={m.cvegeo}
              id={`${id}-${m.cvegeo}`}
              role="option"
              aria-selected={m.cvegeo === valor}
              data-activo={i === activo ? "si" : "no"}
              // mousedown para elegir antes de que el blur cierre la lista.
              onMouseDown={(e) => {
                e.preventDefault()
                tomar(m)
                ;(document.activeElement as HTMLElement | null)?.blur()
              }}
            >
              {m.nombre}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
