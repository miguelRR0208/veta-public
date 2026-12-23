/**
 * Selector de botones (C-49): «Todas» más una opción por clave, con su conteo. Un solo valor a la vez; el estado
 * elegido se lee en el botón (aria-pressed) y en su texto en negritas, no solo por el color.
 */
interface Opcion {
  clave: string
  nombre: string
  n: number
}

interface Props {
  etiqueta: string
  todas: string
  opciones: Opcion[]
  valor: string | null
  elegir: (clave: string | null) => void
  /** Opciones necesarias para mostrar el selector (por omisión 2: con una sola, «todas» y ella son lo mismo). */
  minimo?: number
}

export function Eleccion({ etiqueta, todas, opciones, valor, elegir, minimo = 2 }: Props) {
  if (opciones.length < minimo) return null
  return (
    <div className="enct-eleccion" role="group" aria-label={etiqueta}>
      <span className="enct-eleccion-etiqueta" aria-hidden="true">
        {etiqueta}
      </span>
      <button type="button" aria-pressed={valor === null} onClick={() => elegir(null)}>
        {todas}
      </button>
      {opciones.map((o) => (
        <button key={o.clave} type="button" aria-pressed={valor === o.clave} onClick={() => elegir(o.clave)}>
          {o.nombre} <span className="enct-eleccion-n">({o.n})</span>
        </button>
      ))}
    </div>
  )
}
