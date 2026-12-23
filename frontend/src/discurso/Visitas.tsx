/**
 * «Visitas» de la ficha del municipio (UI-04, RF-M2-01): el historial de giras reconstruido de fuentes
 * públicas, no una agenda. Cuando la fecha es la de la nota que informa del evento y no la del evento, se
 * rotula así (R11). El medio propio va marcado (R8) y «con quién» solo trae actores del catálogo (R4, R5).
 * Desde E11 (sesión 4), con campaña activa, una línea arriba con la clase de cobertura del candidato en el
 * municipio y los días desde su última visita (todo el historial; rotulada si la fecha es de la nota).
 */
import type { crearCliente } from "../api/cliente"
import { coberturaDe, formatearIndice } from "../campana/formato"
import { textoDias, useCobertura } from "../gira/datos"
import { type Referencia, useVisitas } from "./datos"
import { FechaDePublicacion, formatearFecha, MedioPropio, plural } from "./Piezas"
import { rotuloTipoEvento } from "./rotulos"
import "./discurso.css"

type Api = ReturnType<typeof crearCliente>

/** La clase del candidato en el municipio y su última visita. Sin campaña o si no se puede leer, no se muestra. */
export function LineaCobertura({ api, cvegeo, campanaId }: { api: Api; cvegeo: string; campanaId: number | null }) {
  const lectura = useCobertura(api, campanaId !== null, null)
  if (lectura?.estado !== "listo") return null
  const c = lectura.datos
  const fila = c.filas.find((f) => f.cvegeo === cvegeo)
  if (!fila) return null
  const clase = coberturaDe(fila.clasificacion)
  return (
    <p className="dis-resumen dis-cobertura">
      Cobertura de <strong>{c.actor.nombre}</strong>:{" "}
      {clase ? (
        <span className="dis-clase">
          <span aria-hidden="true" style={{ color: clase.color }}>
            {clase.icono}
          </span>{" "}
          {clase.nombre}
        </span>
      ) : (
        "sin clase calculada"
      )}
      {fila.lugar !== null && ` · lugar ${fila.lugar} en la prioridad (índice ${formatearIndice(fila.indice)})`}
      {" · "}
      {fila.ultima_visita ? (
        <>
          última visita {textoDias(fila.dias_desde_ultima)} ({formatearFecha(fila.ultima_visita)}){" "}
          {fila.ultima_visita_es_publicacion && <FechaDePublicacion />}
        </>
      ) : (
        "sin visita registrada"
      )}
      {c.base && !c.base.suficiente && <span className="dis-fuente"> Base insuficiente: con pocos documentos casi todo sale como ignorado.</span>}
    </p>
  )
}

interface Props {
  api: Api
  cvegeo: string
  nombre: string
  abrir: (r: Referencia) => void
  /** Campaña activa: con ella se muestra la línea de cobertura del candidato (E11). */
  campanaId?: number | null
}

export function Visitas({ api, cvegeo, nombre, abrir, campanaId = null }: Props) {
  const linea = <LineaCobertura api={api} cvegeo={cvegeo} campanaId={campanaId} />
  return (
    <>
      {linea}
      <ListaVisitas api={api} cvegeo={cvegeo} nombre={nombre} abrir={abrir} />
    </>
  )
}

function ListaVisitas({ api, cvegeo, nombre, abrir }: Omit<Props, "campanaId">) {
  const lectura = useVisitas(api, cvegeo)

  if (lectura.estado === "cargando") {
    return (
      <p className="texto-2" role="status">
        Leyendo las visitas…
      </p>
    )
  }
  if (lectura.estado === "error") return <p className="aviso aviso-critico">No se pudieron leer las visitas de este municipio.</p>

  const v = lectura.datos
  if (v.total === 0) return <p className="texto-2">Todavía no hay visitas registradas en {nombre}.</p>

  return (
    <div className="dis">
      <p className="dis-resumen">
        <strong>{plural(v.total, "visita registrada", "visitas registradas")}</strong> en {nombre}:{" "}
        {plural(v.con_fecha_del_evento, "con la fecha del evento", "con la fecha del evento")} y{" "}
        {plural(v.con_fecha_de_publicacion, "con la fecha de la nota", "con la fecha de la nota")} que lo informa.
      </p>
      <ul className="dis-actores">
        {v.por_actor.map((a) => (
          <li key={a.actor.clave}>
            <strong>{a.actor.nombre}</strong>: {plural(a.visitas, "visita", "visitas")}
          </li>
        ))}
      </ul>
      <p className="terr-nota">
        Se reconstruye de notas y videos públicos: no es la agenda de nadie y puede no incluir todas las visitas.
      </p>

      <h3>Más reciente primero</h3>
      <ul className="dis-lista">
        {v.visitas.map((x) => (
          <li key={x.evento_id}>
            <article className="dis-item" aria-label={`Visita de ${x.actor.nombre}, ${formatearFecha(x.fecha)}`}>
              <header>
                <strong>{x.actor.nombre}</strong>
                <span className="dis-insignia">{rotuloTipoEvento(x.tipo)}</span>
              </header>
              <p className="dis-fecha">
                {formatearFecha(x.fecha)} {x.fecha_es_publicacion && <FechaDePublicacion />}
                {x.localidad && ` · ${x.localidad}`}
              </p>
              {x.con_quien.length > 0 && <p className="dis-fuente">Con: {x.con_quien.join(", ")}</p>}
              <p className="dis-fuente">
                {x.documento_titulo ?? "Documento sin título"}
                {x.medio && ` · ${x.medio}`} {x.medio_propio && <MedioPropio />}
              </p>
              <button type="button" className="dis-boton" onClick={() => abrir({ tipo: "evento", clave: x.evento_id })}>
                Ver evidencia
              </button>
            </article>
          </li>
        ))}
      </ul>
    </div>
  )
}
