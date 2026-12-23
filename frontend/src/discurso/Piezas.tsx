/** Piezas comunes de «Lo que se dice», «Visitas» y el visor: el medio propio y la fecha de publicación. */
import { formatearFecha } from "../territorial/formato"

/** R8: un medio propio del aspirante nunca es cobertura independiente. Siempre con texto, no solo color. */
export function MedioPropio() {
  return (
    <span className="dis-insignia dis-propio" title="Medio propio del aspirante: no cuenta como cobertura independiente">
      <span aria-hidden="true">◆</span> Medio propio
    </span>
  )
}

/** R11: la fecha de una nota no es la fecha de la visita. */
export function FechaDePublicacion() {
  return (
    <span className="dis-insignia" title="La fecha es la de la nota o el video que informa del evento, no la del evento">
      Fecha de publicación de la nota
    </span>
  )
}

export function plural(n: number, singular: string, plurales: string): string {
  return `${new Intl.NumberFormat("es-MX").format(n)} ${n === 1 ? singular : plurales}`
}

export { formatearFecha }
