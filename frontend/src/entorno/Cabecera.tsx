/**
 * Cabecera de la vista «Por actor» (UI-08, rediseño del 16 nov 2026): el nombre grande, el periodo y una franja de
 * cifras que ya trae la API. La base de cálculo (R11) y la advertencia de comparación desigual van dentro, como
 * líneas discretas. Mientras la lectura llega solo se ve el nombre.
 */
import { plural } from "../discurso/Piezas"
import { formatearFecha } from "../territorial/formato"
import type { Menciones } from "./conversacion"
import { Kpi, Kpis } from "./Visuales"

const FUENTE: Record<string, string> = { prensa: "prensa", video: "video", legislativo: "registro legislativo", oficial: "registro oficial" }
const entero = (n: number) => new Intl.NumberFormat("es-MX").format(n)

export function CabeceraActor({
  nombre,
  candidato,
  m,
  propuestas,
  percepciones,
  aviso,
}: {
  nombre: string
  candidato: boolean
  m: Menciones | null
  /** Propuestas consolidadas en el periodo (de la matriz de temas). */
  propuestas: number | null
  /** Percepciones sobre el actor en el periodo. */
  percepciones: number | null
  /** Advertencia de comparación desigual (solo cuando la lectura de la pestaña la trae). */
  aviso: string | null
}) {
  const base = m?.base
  const fuentes = base?.fuentes.map(([f, n]) => `${FUENTE[f] ?? f} ${n}`).join(", ")
  return (
    <header className="ento-cabecera">
      <div className="ento-cab-titulo">
        <p className="ento-cab-rol">{candidato ? "Candidato de la campaña" : "Rival"}</p>
        <h2 className="ento-cab-nombre">{nombre}</h2>
        {m && (
          <p className="ento-cab-periodo">
            Periodo del {formatearFecha(m.periodo.desde)} al {formatearFecha(m.periodo.hasta)}
          </p>
        )}
      </div>
      {m && base && (
        <Kpis oscuro>
          <Kpi valor={entero(base.afirmaciones)} rotulo="Afirmaciones" detalle={`en ${plural(base.documentos, "documento", "documentos")}`} />
          <Kpi valor={entero(m.dicen_de.afirmaciones)} rotulo="Lo nombran otros actores" />
          {percepciones !== null && <Kpi valor={entero(percepciones)} rotulo="Percepciones" detalle="lo que se dice de él" />}
          {propuestas !== null && <Kpi valor={entero(propuestas)} rotulo="Propuestas" detalle="con respaldo en el periodo" />}
          <Kpi
            valor={entero(base.documentos_medio_propio)}
            rotulo="Documentos de medio propio"
            detalle={base.documentos_medio_propio > 0 ? "no cuentan como cobertura independiente" : undefined}
          />
        </Kpis>
      )}
      {base && (
        <p className="ento-cab-base">
          {base.primera && base.ultima
            ? `Base de cálculo: del ${formatearFecha(base.primera)} al ${formatearFecha(base.ultima)}${fuentes ? ` (${fuentes})` : ""}.`
            : "Base de cálculo: sin datos en el periodo."}
        </p>
      )}
      {aviso && <p className="ento-cab-aviso">Aviso: {aviso}</p>}
    </header>
  )
}
