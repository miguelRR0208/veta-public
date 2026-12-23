/** Piezas compartidas por los modos del tablero. */
import type { AmbitoPanel } from "./datos"

/** Lo que se va a dibujar, agrupado por tema, mientras no se pulse «Ver gráficas». */
export function Vacio({
  titulo,
  ambitos,
  seleccion,
  ver,
  puedeVer,
  textoVer,
}: {
  titulo: string
  ambitos: AmbitoPanel[]
  seleccion: string[]
  ver: () => void
  puedeVer: boolean
  textoVer: string
}) {
  const elegidos = new Set(seleccion)
  const grupos = ambitos.flatMap((a) =>
    a.temas
      .map((t) => ({ clave: `${a.clave}/${t.clave}`, ambito: a.clave, nombre: t.nombre, indicadores: t.indicadores.filter((i) => elegidos.has(i.clave)) }))
      .filter((g) => g.indicadores.length > 0),
  )
  return (
    <section className="tab-vacio" aria-label="Lo que se va a dibujar">
      <h3>{titulo}</h3>
      <p>
        {seleccion.length === 0
          ? "Elige en el panel de indicadores lo que quieres ver."
          : "Revisa la selección en el panel y pulsa el botón para dibujarla. Nada se carga antes."}
      </p>
      {grupos.length > 0 && (
        <div className="tab-pv">
          {grupos.map((g) => (
            <div key={g.clave} data-ambito={g.ambito}>
              <h4>{g.nombre}</h4>
              <ul>
                {g.indicadores.map((i) => (
                  <li key={i.clave}>{i.nombre}</li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}
      <button type="button" className="tab-primario" onClick={ver} disabled={!puedeVer}>
        {textoVer}
      </button>
    </section>
  )
}

/** «Más alto» / «Más bajo» con su triángulo (nunca «mejor» o «peor»). */
export function Etiqueta({ sube, texto }: { sube: boolean; texto: string }) {
  return (
    <span className="tab-tg">
      <span aria-hidden="true">{sube ? "▲" : "▼"}</span> {texto}
    </span>
  )
}
