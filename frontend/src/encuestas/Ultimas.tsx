/**
 * Franja «La última de cada casa» de UI-09 (C-49). Filtros por casa y por mes. Con «Todas las casas»: una tarjeta
 * por casa con su encuesta más reciente (del mes elegido, si hay uno), barras por actor de mayor a menor y el margen
 * de error como bigote. Al elegir una casa: cada una de sus encuestas por separado, en barras laterales grandes con
 * su lugar, su margen y una línea punteada que marca hasta dónde llega el empate técnico con el primero. Las casas
 * no se promedian ni se combinan (R10, R11): cada tarjeta es una sola encuesta y un solo escenario.
 */
import { type CSSProperties, useMemo, useState } from "react"

import { formatearFecha } from "../territorial/formato"
import type { Serie } from "./datos"
import { Eleccion } from "./Eleccion"
import {
  COLOR_BASE,
  COLORES,
  type EncuestaCasa,
  encuestasPorCasa,
  formatoPct,
  franjaEmpate,
  nombreMes,
  seriesDelMes,
  textoVeredictoUltima,
  ultimasPorCasa,
  type VistaEscenario,
} from "./graficas"

interface Props {
  series: readonly Serie[]
  nombreCasa: (clave: string) => string
  nombreMetrica: (clave: string) => string
}

const margenTexto = (m: number) => `±${m.toLocaleString("es-MX", { maximumFractionDigits: 1 })}`

function escalaDe(vistas: readonly VistaEscenario[]): number {
  const tope = Math.max(0, ...vistas.flatMap((v) => v.filas.map((f) => f.superior ?? f.valor)))
  return Math.max(10, Math.ceil(tope / 10) * 10)
}

function Insignia({ vista }: { vista: VistaEscenario }) {
  const texto = textoVeredictoUltima(vista)
  if (texto)
    return (
      <p className="enct-insignia" data-tipo={vista.veredicto}>
        {texto}
      </p>
    )
  if (vista.margen === null)
    return (
      <p className="enct-insignia" data-tipo="sin_margen">
        Sin margen publicado
      </p>
    )
  return null
}

/** Barras laterales de un escenario: lugar, nombre, barra con su margen y la cifra en grande. */
function BarrasCasa({ vista, escala, color }: { vista: VistaEscenario; escala: number; color: (actor: string) => string }) {
  const pct = (v: number) => `${Math.min(100, Math.max(0, (v / escala) * 100))}%`
  const paso = escala <= 50 ? 10 : 20
  const marcas = Array.from({ length: Math.floor(escala / paso) + 1 }, (_, i) => i * paso)
  const franja = franjaEmpate(vista)
  const empatados = new Set(franja?.empatados ?? [])
  const rejilla = { "--enct-paso": `${(paso / escala) * 100}%` } as CSSProperties
  return (
    <div className="enct-lat">
      <ol className="enct-lat-filas">
        {vista.filas.map((f, i) => {
          const c = color(f.actor)
          return (
            <li key={f.actor} className="enct-lat-fila" data-primero={i === 0 ? "si" : undefined}>
              <span className="enct-lat-lugar" aria-hidden="true">
                {i + 1}
              </span>
              <span className="enct-lat-nombre">
                {f.nombre}
                {i > 0 && empatados.has(f.actor) && <span className="enct-lat-marca">En empate con el primero</span>}
              </span>
              <span className="enct-lat-pista" style={rejilla} aria-hidden="true">
                <span className="enct-lat-barra" style={{ width: pct(f.valor), background: c }} />
                {f.inferior !== null && f.superior !== null && (
                  <span className="enct-bigote enct-lat-bigote" style={{ left: pct(f.inferior), width: `calc(${pct(f.superior)} - ${pct(f.inferior)})` }} />
                )}
                {franja && <span className="enct-lat-corte" style={{ left: pct(franja.desde) }} />}
              </span>
              <span className="enct-lat-valor">
                {formatoPct(f.valor)}
                <small>{f.margen !== null ? margenTexto(f.margen) : "sin margen"}</small>
              </span>
            </li>
          )
        })}
      </ol>
      <div className="enct-lat-eje" aria-hidden="true">
        <span className="enct-lat-marcas">
          {marcas.map((m) => (
            <span key={m} style={{ left: pct(m) }}>
              {m} %
            </span>
          ))}
        </span>
      </div>
      <p className="enct-rango-leyenda">
        <span>
          <span className="enct-ley-bigote" aria-hidden="true" /> Margen de error publicado
        </span>
        {franja && (
          <span>
            <span className="enct-ley-corte" aria-hidden="true" /> Hasta aquí, empate técnico con el primero ({margenTexto(vista.margen ?? 0)})
          </span>
        )}
      </p>
    </div>
  )
}

function EncuestaSola({
  e,
  escala,
  color,
  nombreMetrica,
}: {
  e: EncuestaCasa
  escala: number
  color: (actor: string) => string
  nombreMetrica: (clave: string) => string
}) {
  const [indice, setIndice] = useState(0)
  const vista = e.vistas[indice] ?? e.vistas[0]
  if (!vista) return null
  return (
    <li className="enct-casa enct-encuesta">
      <div className="enct-casa-cabecera">
        <h3>
          {formatearFecha(e.fecha)}
          {e.tipoFecha === "publicacion" ? <span className="enct-casa-tipo"> (publicación de la nota)</span> : null}
        </h3>
        <p>
          {vista.escenarioNombre}
          {vista.metrica !== "intencion_bruta" ? `, ${nombreMetrica(vista.metrica)}` : ""}
        </p>
      </div>
      {e.vistas.length > 1 && (
        <div className="enct-eleccion enct-eleccion-chica" role="group" aria-label={`Escenario de la encuesta del ${formatearFecha(e.fecha)}`}>
          {e.vistas.map((v, i) => (
            <button key={`${v.metrica}|${v.escenario}`} type="button" aria-pressed={i === indice} onClick={() => setIndice(i)}>
              {v.escenarioNombre}
              {v.metrica !== "intencion_bruta" ? `, ${nombreMetrica(v.metrica)}` : ""}
            </button>
          ))}
        </div>
      )}
      <BarrasCasa vista={vista} escala={escala} color={color} />
      <Insignia vista={vista} />
    </li>
  )
}

export function Ultimas({ series, nombreCasa, nombreMetrica }: Props) {
  const [mes, setMes] = useState("")
  const [casa, setCasa] = useState<string | null>(null)
  const meses = useMemo(
    () => [...new Set(series.filter((s) => s.grupo === "candidato").flatMap((s) => s.puntos.map((p) => p.fecha.slice(0, 7))))].sort().reverse(),
    [series],
  )
  const delMes = useMemo(() => seriesDelMes(series, meses.includes(mes) ? mes : ""), [series, meses, mes])
  const ultimas = useMemo(() => ultimasPorCasa(delMes), [delMes])
  const porCasa = useMemo(() => encuestasPorCasa(delMes), [delMes])
  // Sin ninguna encuesta de candidato no hay franja (el mes vacío nunca la esconde).
  if (meses.length === 0) return null

  // Un color por actor, igual en todas las tarjetas, en las dos vistas y en cualquier mes.
  const actores = [...new Set(series.filter((s) => s.grupo === "candidato").map((s) => s.actor))].sort((a, b) => a.localeCompare(b, "es"))
  const color = (actor: string) => COLORES[actores.indexOf(actor)] ?? COLOR_BASE
  const opciones = ultimas.map((u) => ({ clave: u.casa, nombre: nombreCasa(u.casa), n: porCasa.get(u.casa)?.length ?? 0 }))
  const elegida = casa !== null && porCasa.has(casa) ? casa : null
  const mesActivo = meses.includes(mes) ? mes : ""
  const enMes = mesActivo ? ` en ${nombreMes(mesActivo)}` : ""

  // Vista de todas: escala común para que las barras de casas distintas se comparen a ojo.
  const escalaTodas = escalaDe(ultimas)
  const pct = (v: number) => `${Math.min(100, Math.max(0, (v / escalaTodas) * 100))}%`
  const deLaCasa = elegida ? (porCasa.get(elegida) ?? []) : []
  // Vista de una casa: escala común a todas sus encuestas, para ver a ojo cómo se movió cada actor.
  const escalaCasa = escalaDe(deLaCasa.flatMap((x) => x.vistas))

  return (
    <section className="enct-ultimas" aria-labelledby="enct-ultimas-titulo">
      <h2 id="enct-ultimas-titulo">La última de cada casa</h2>
      <p className="enct-nota">
        {elegida
          ? `Todas las encuestas de ${nombreCasa(elegida)}${enMes}, de la más reciente a la más vieja. Cada una por separado; VETA no promedia ni hace encuestas (R10).`
          : `La más reciente de cada casa${enMes}. Cada casa por separado; VETA no promedia ni hace encuestas (R10).`}
      </p>
      <div className="enct-ultimas-filtros">
        <label className="enct-mes">
          Mes
          <select
            value={mesActivo}
            onChange={(e) => {
              const nuevo = e.target.value
              setMes(nuevo)
              // Si la casa elegida no publicó en ese mes se vuelve a «Todas las casas» y no reaparece sola después.
              if (casa !== null && !encuestasPorCasa(seriesDelMes(series, nuevo)).has(casa)) setCasa(null)
            }}
          >
            <option value="">Todos los meses</option>
            {meses.map((m) => (
              <option key={m} value={m}>
                {nombreMes(m)}
              </option>
            ))}
          </select>
        </label>
        <Eleccion etiqueta="Casa encuestadora" todas="Todas las casas" opciones={opciones} valor={elegida} elegir={setCasa} minimo={1} />
      </div>
      {ultimas.length === 0 ? (
        <p className="enct-sin" role="status">
          Ninguna casa publicó encuestas de candidatos{enMes}.
        </p>
      ) : elegida ? (
        <ul className="enct-casas enct-casas-sola">
          {deLaCasa.map((e) => (
            <EncuestaSola key={e.encuesta} e={e} escala={escalaCasa} color={color} nombreMetrica={nombreMetrica} />
          ))}
        </ul>
      ) : (
        <ul className="enct-casas">
          {ultimas.map((u) => {
            const n = porCasa.get(u.casa)?.length ?? 0
            const texto = n === 1 ? "Ver su encuesta" : `Ver sus ${n} encuestas`
            return (
              <li key={u.casa} className="enct-casa">
                <div className="enct-casa-cabecera">
                  <h3>{nombreCasa(u.casa)}</h3>
                  <p>
                    {formatearFecha(u.fecha)}
                    {u.tipoFecha === "publicacion" ? " (publicación de la nota)" : ""}, {u.escenarioNombre}
                    {u.metrica !== "intencion_bruta" ? `, ${nombreMetrica(u.metrica)}` : ""}
                  </p>
                </div>
                <ul className="enct-barras">
                  {u.filas.map((f) => (
                    <li key={f.actor} className="enct-barra-fila">
                      <span className="enct-barra-nombre">{f.nombre}</span>
                      <span className="enct-pista" aria-hidden="true">
                        <span className="enct-barra" style={{ width: pct(f.valor), background: color(f.actor) }} />
                        {f.inferior !== null && f.superior !== null && (
                          <span className="enct-bigote" style={{ left: pct(f.inferior), width: `calc(${pct(f.superior)} - ${pct(f.inferior)})` }} />
                        )}
                      </span>
                      <span className="enct-barra-valor">
                        {formatoPct(f.valor)}
                        {f.margen !== null && <small> {margenTexto(f.margen)}</small>}
                      </span>
                    </li>
                  ))}
                </ul>
                <Insignia vista={u} />
                {n > 0 && (
                  <button type="button" className="enct-ver-casa" aria-label={`${texto} de ${nombreCasa(u.casa)}`} onClick={() => setCasa(u.casa)}>
                    {texto}
                  </button>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
