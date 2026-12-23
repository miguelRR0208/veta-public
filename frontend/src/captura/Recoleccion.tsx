/**
 * C-36 (diseño aprobado el 15 nov 2026): franja «Recolección» arriba de la lista de lotes. Dice cuándo fue la última
 * búsqueda de notas, qué encontró (en ámbar si no hizo ninguna consulta, C-34), cuándo es la próxima automática y
 * cuántas notas esperan lectura manual. «Buscar notas ahora» lanza la misma corrida que «Lanzar corrida» del panel,
 * con el rango prellenado desde donde terminó la última; mientras corre se puede seguir trabajando.
 */
import { useEffect, useRef, useState } from "react"

import type { crearCliente } from "../api/cliente"
import { plural } from "../discurso/Piezas"
import { formatearFecha } from "../territorial/formato"
import { acciones, type Recoleccion, useRecoleccion } from "./datos"

type Api = ReturnType<typeof crearCliente>

const CONSULTA_CADA_MS = 10_000
const DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
const MOMENTO = new Intl.DateTimeFormat("es-MX", { weekday: "long", day: "numeric", month: "long", hour: "numeric", minute: "2-digit" })

/** AAAA-MM-DD más o menos días (sin zona horaria). */
export function moverDia(fecha: string, dias: number): string {
  const d = new Date(`${fecha}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + dias)
  return d.toISOString().slice(0, 10)
}

function textoProxima(r: Recoleccion): string {
  if (!r.con_campana) return "Elige una campaña activa para ver su búsqueda automática."
  if (!r.activa || r.proxima === null) return "La búsqueda automática de esta campaña está apagada."
  const proxima = new Date(r.proxima)
  if (proxima.getTime() - Date.now() < 60 * 60 * 1000) return "Próxima búsqueda automática: en la próxima hora."
  const ritmo = r.dia_semana !== null && r.hora ? ` (cada ${DIAS[r.dia_semana]} a las ${r.hora})` : ""
  return `Próxima búsqueda automática: ${MOMENTO.format(proxima)}${ritmo}.`
}

export function FranjaRecoleccion({ api, alTerminar }: { api: Api; alTerminar: (lotes: string[]) => void }) {
  const [version, setVersion] = useState(0)
  const lectura = useRecoleccion(api, version)
  const [abierto, setAbierto] = useState(false)
  const [desde, setDesde] = useState("")
  const [hasta, setHasta] = useState("") // incluido: se envía con un día más
  const [enviando, setEnviando] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const estaba = useRef(false)

  const datos = lectura.estado === "listo" ? lectura.datos : null
  const enCurso = datos?.en_curso ?? false

  // Mientras hay una búsqueda en curso, se consulta su estado; al terminar se avisa a la lista de lotes.
  useEffect(() => {
    if (!enCurso) return
    const reloj = window.setInterval(() => setVersion((v) => v + 1), CONSULTA_CADA_MS)
    return () => window.clearInterval(reloj)
  }, [enCurso])
  useEffect(() => {
    if (datos === null) return
    if (estaba.current && !datos.en_curso) alTerminar(datos.ultimo?.lotes ?? [])
    estaba.current = datos.en_curso
  }, [datos, alTerminar])

  const abrir = () => {
    if (datos === null) return
    setDesde(datos.desde_sugerido)
    setHasta(moverDia(datos.hasta_sugerido, -1))
    setError(null)
    setAbierto(true)
  }

  const buscar = async () => {
    setEnviando(true)
    setError(null)
    const r = await acciones(api).buscarNotas(desde, moverDia(hasta, 1))
    setEnviando(false)
    if (!r.ok) {
      setError(r.mensaje)
      return
    }
    setAbierto(false)
    setVersion((v) => v + 1)
  }

  return (
    <section className="cap-recoleccion" aria-labelledby="cap-recoleccion-titulo">
      <div className="cap-recoleccion-cabeza">
        <h2 id="cap-recoleccion-titulo">Recolección de notas</h2>
        {datos !== null && (
          <button
            type="button"
            className="dis-boton"
            onClick={abierto ? () => setAbierto(false) : abrir}
            disabled={!datos.con_campana || enCurso}
            aria-expanded={abierto}
            aria-controls="cap-recoleccion-formulario"
          >
            {abierto ? "Cancelar" : "Buscar notas ahora"}
          </button>
        )}
      </div>
      {lectura.estado === "cargando" && (
        <p className="texto-2" role="status">
          Leyendo la recolección…
        </p>
      )}
      {lectura.estado === "error" && <p className="aviso aviso-critico cap-aviso">No se pudo leer la recolección.</p>}
      {datos !== null && (
        <>
          <div role="status" aria-live="polite">
            {enCurso ? (
              <p className="cap-recoleccion-curso">
                <span className="cap-girando" aria-hidden="true" /> Buscando notas. Puede tardar varios minutos: puedes seguir trabajando.
              </p>
            ) : (
              <UltimaBusqueda datos={datos} />
            )}
          </div>
          <p className="texto-2">{textoProxima(datos)}</p>
          {datos.lectura_manual > 0 && (
            <p className="texto-2">
              <a href="/admin/entorno/lecturamanual/">
                {plural(datos.lectura_manual, "nota espera", "notas esperan")} lectura manual
              </a>{" "}
              (medios que no dejan leerlas solas; se abre en el panel).
            </p>
          )}
          {abierto && (
            <form
              id="cap-recoleccion-formulario"
              className="cap-recoleccion-formulario"
              onSubmit={(e) => {
                e.preventDefault()
                void buscar()
              }}
            >
              <label>
                Desde
                <input type="date" value={desde} required onChange={(e) => setDesde(e.target.value)} />
              </label>
              <label>
                Hasta (incluido)
                <input type="date" value={hasta} required onChange={(e) => setHasta(e.target.value)} />
              </label>
              <p className="texto-2">
                Busca en Google News y en los sitios con WordPress con las búsquedas de los actores y de la demanda por
                municipio. A lo más {datos.max_dias} días por búsqueda.
              </p>
              <button type="submit" className="dis-boton" disabled={enviando || !desde || !hasta}>
                {enviando ? "Enviando…" : "Buscar"}
              </button>
              {error && (
                <p className="aviso aviso-critico cap-aviso" role="alert">
                  {error}
                </p>
              )}
            </form>
          )}
        </>
      )}
    </section>
  )
}

function UltimaBusqueda({ datos }: { datos: Recoleccion }) {
  const u = datos.ultimo
  if (!datos.con_campana) return <p className="texto-2">Elige una campaña activa para buscar notas.</p>
  if (u === null || datos.ultima_corrida === null) return <p className="texto-2">Esta campaña todavía no ha buscado notas.</p>
  const cuando = MOMENTO.format(new Date(datos.ultima_corrida))
  const periodo = u.desde && u.hasta ? ` (notas del ${formatearFecha(u.desde)} al ${formatearFecha(moverDia(u.hasta, -1))})` : ""
  if (!u.valida)
    return (
      <p className="aviso aviso-ambar cap-aviso">
        <span aria-hidden="true">▲</span> La última búsqueda ({cuando}) no hizo ninguna consulta o fallaron todas: su periodo no se dio
        por buscado y la siguiente lo vuelve a cubrir.
      </p>
    )
  return (
    <p>
      Última búsqueda: {cuando}
      {periodo}. Encontró {plural(u.encontradas, "nota", "notas")}, {plural(u.nuevas, "nueva", "nuevas")};{" "}
      {plural(u.a_lectura_manual, "fue", "fueron")} a lectura manual; {plural(u.lotes.length, "lote nuevo", "lotes nuevos")}
      {u.errores > 0 ? `; ${plural(u.errores, "consulta falló", "consultas fallaron")}` : ""}.
    </p>
  )
}
