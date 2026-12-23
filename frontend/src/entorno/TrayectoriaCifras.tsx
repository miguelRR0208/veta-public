/**
 * Pestañas «Trayectoria» y «Verificador de cifras» de UI-08 (E8, sesión 7; rediseños del 16 nov y del 9 dic 2026).
 * - Trayectoria: un filtro de fecha (atajos o rango) que aplica a todo lo de la pestaña; el tipo y la búsqueda
 *   por título; cargos y comisiones en línea de tiempo; actividad legislativa por año y sentido del voto; y los
 *   registros por tema, plegados, de 25 en 25 («Ver 25 más») para que todos se puedan leer en orden.
 * - Verificador: el estado de cada cifra como filtro y, debajo, cada cifra con su tarjeta completa: lo que dijo,
 *   el valor citado, el oficial comparable, la diferencia, la fuente y de dónde salió.
 * Todo es para revisión humana (R7); el cotejo solo compara lo comparable (R11).
 */
import { useState } from "react"

import { formatearFecha } from "../territorial/formato"
import { MedioPropio } from "../discurso/Piezas"
import type { Cita } from "./conversacion"
import {
  type Cifra,
  agruparCifras,
  fechaRegistro,
  type RegistroTrayectoria,
  SIN_TEMA,
  temasOrdenados,
  type Trayectoria as DatosTrayectoria,
} from "./datos"
import { AUTORIA, ESTADO_CIFRA, MARCA, MOTIVO, SENTIDO_VOTO, TIPO_TRAYECTORIA } from "./rotulos"
import { InsigniaVerificacion } from "./Visuales"

const numero = (v: string | number | null | undefined, unidad = "") =>
  v === null || v === undefined
    ? "—"
    : Number(v).toLocaleString("es-MX", { maximumFractionDigits: 2, useGrouping: !/^años?$/i.test(unidad.trim()) })
const entero = (n: number) => n.toLocaleString("es-MX")
const POR_PAGINA = 25
const CARRERA = new Set(["cargo", "comision", "candidatura"])
const LEGISLATIVO = ["votacion", "iniciativa", "punto_acuerdo"] as const

type Atajo = "todo" | "anio" | "cinco" | "rango"
const ATAJOS: [Atajo, string][] = [
  ["todo", "Todo"],
  ["anio", "Último año"],
  ["cinco", "Últimos 5 años"],
  ["rango", "Rango…"],
]

/** Registros dentro del filtro de fecha (función pura; `hoy` en AAAA-MM-DD). */
export function enFecha(registros: readonly RegistroTrayectoria[], atajo: Atajo, desde: string, hasta: string, hoy: string): RegistroTrayectoria[] {
  if (atajo === "todo") return [...registros]
  if (atajo === "rango") return registros.filter((r) => (!desde || r.fecha >= desde) && (!hasta || r.fecha <= hasta))
  const anios = atajo === "anio" ? 1 : 5
  const inicio = `${Number(hoy.slice(0, 4)) - anios}${hoy.slice(4)}`
  return registros.filter((r) => r.fecha >= inicio && r.fecha <= hoy)
}

function TablaRegistros({ registros, nombre }: { registros: RegistroTrayectoria[]; nombre: string }) {
  const [cuantos, setCuantos] = useState(POR_PAGINA)
  const visibles = registros.slice(0, cuantos)
  return (
    <>
      <div className="enc-tabla-marco" tabIndex={0} role="region" aria-label={`Registros del tema ${nombre} (se desplaza a lo ancho)`}>
        <table className="enc-tabla">
          <caption className="sr-only">Registros del tema {nombre}, del más reciente al más antiguo</caption>
          <thead>
            <tr>
              <th scope="col">Fecha</th>
              <th scope="col">Registro</th>
              <th scope="col">Voto o autoría</th>
              <th scope="col">Fuente</th>
            </tr>
          </thead>
          <tbody>
            {visibles.map((r) => (
              <tr key={r.registro_id}>
                <td className="ento-celda-fecha">{fechaRegistro(r.fecha, r.fecha_precision, formatearFecha)}</td>
                <td>
                  <span className="enc-sub">{TIPO_TRAYECTORIA[r.tipo] ?? r.tipo}</span>
                  {r.descripcion}
                  {r.resultado && <span className="enc-sub">Resultado: {r.resultado}</span>}
                </td>
                <td>
                  {r.sentido_voto ? (
                    <span className="ento-voto" data-voto={r.sentido_voto}>
                      {SENTIDO_VOTO[r.sentido_voto] ?? r.sentido_voto}
                    </span>
                  ) : r.autoria ? (
                    <span className="dis-insignia">{AUTORIA[r.autoria] ?? r.autoria}</span>
                  ) : (
                    "—"
                  )}
                </td>
                <td>
                  {r.fuente_oficial_url ? (
                    <a href={r.fuente_oficial_url} target="_blank" rel="noreferrer" className="enc-enlace">
                      Fuente oficial
                    </a>
                  ) : (
                    <InsigniaVerificacion estado={r.estado_verificacion} />
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {registros.length > POR_PAGINA && (
        <p className="ento-mas-fila">
          <span className="ento-detalle">
            {visibles.length} de {registros.length}
          </span>
          {cuantos < registros.length && (
            <button type="button" className="conv-mas ento-mas" onClick={() => setCuantos(cuantos + POR_PAGINA)}>
              Ver {Math.min(POR_PAGINA, registros.length - cuantos)} más
            </button>
          )}
          {cuantos > POR_PAGINA && (
            <button type="button" className="conv-mas ento-mas" onClick={() => setCuantos(POR_PAGINA)}>
              Ver menos
            </button>
          )}
        </p>
      )}
    </>
  )
}

export function Trayectoria({ t, hoy }: { t: DatosTrayectoria; hoy: string }) {
  const [atajo, setAtajo] = useState<Atajo>("todo")
  const [desde, setDesde] = useState("")
  const [hasta, setHasta] = useState("")
  const [tipo, setTipo] = useState("todos")
  const [busqueda, setBusqueda] = useState("")
  const nombreTema = (c: string) => (c === SIN_TEMA ? "Sin tema" : c)
  const fechados = enFecha(t.registros, atajo, desde, hasta, hoy)
  const porTipo = new Map<string, number>()
  for (const r of fechados) porTipo.set(r.tipo, (porTipo.get(r.tipo) ?? 0) + 1)
  const filtro = busqueda.trim().toLocaleLowerCase("es")
  const visibles = fechados.filter((r) => (tipo === "todos" || r.tipo === tipo) && (!filtro || r.descripcion.toLocaleLowerCase("es").includes(filtro)))
  const temas = temasOrdenados({ ...t, registros: visibles })
  const carrera = fechados.filter((r) => CARRERA.has(r.tipo)).sort((a, b) => a.fecha.localeCompare(b.fecha))
  const anios = [...new Set(fechados.filter((r) => (LEGISLATIVO as readonly string[]).includes(r.tipo)).map((r) => r.fecha.slice(0, 4)))].sort()
  const porAnio = anios.map((a) => ({ anio: a, cuenta: LEGISLATIVO.map((k) => fechados.filter((r) => r.tipo === k && r.fecha.startsWith(a)).length) }))
  const maxAnio = Math.max(1, ...porAnio.map((x) => x.cuenta.reduce((s, n) => s + n, 0)))
  const votos = fechados.filter((r) => r.tipo === "votacion" && r.sentido_voto)
  // Los sentidos del catálogo y, si llegara otro, aparte: la barra siempre suma el total.
  const otros = votos.filter((r) => !(r.sentido_voto && r.sentido_voto in SENTIDO_VOTO)).length
  const sentidos = [...Object.keys(SENTIDO_VOTO).map((k) => [k, votos.filter((r) => r.sentido_voto === k).length] as const), ...(otros ? [["otro", otros] as const] : [])]
  return (
    <div className="conv">
      <section className="ento-tarjeta ento-filtros-tray" aria-label="Filtros de la trayectoria">
        <div className="ento-chips" role="group" aria-label="Fecha">
          <span className="ento-chips-titulo">Fecha</span>
          {ATAJOS.map(([k, texto]) => (
            <button key={k} type="button" aria-pressed={atajo === k} onClick={() => setAtajo(k)}>
              {texto}
            </button>
          ))}
          {atajo === "rango" && (
            <>
              <label>
                Desde <input type="date" value={desde} onChange={(e) => setDesde(e.target.value)} />
              </label>
              <label>
                Hasta <input type="date" value={hasta} onChange={(e) => setHasta(e.target.value)} />
              </label>
            </>
          )}
        </div>
        <div className="ento-chips" role="group" aria-label="Tipo de registro">
          <span className="ento-chips-titulo">Tipo</span>
          <button type="button" aria-pressed={tipo === "todos"} onClick={() => setTipo("todos")}>
            Todos <span className="ento-chip-n">{fechados.length}</span>
          </button>
          {[...porTipo.entries()]
            .sort(([, a], [, b]) => b - a)
            .map(([k, n]) => (
              <button key={k} type="button" aria-pressed={tipo === k} onClick={() => setTipo(tipo === k ? "todos" : k)}>
                {TIPO_TRAYECTORIA[k] ?? k} <span className="ento-chip-n">{n}</span>
              </button>
            ))}
        </div>
        <label className="ento-buscar">
          Buscar en el título
          <input type="search" value={busqueda} onChange={(e) => setBusqueda(e.target.value)} placeholder="p. ej. minería, telecomunicaciones" />
        </label>
        <p className="ento-nota">
          Registros oficiales (SITL y captura con fuente). El filtro de fecha aplica a toda la pestaña; el tipo y la búsqueda, a la lista de
          registros.
        </p>
      </section>

      {atajo === "rango" && desde && hasta && desde > hasta ? (
        <p className="ento-vacio">El rango está al revés: «desde» es posterior a «hasta».</p>
      ) : fechados.length === 0 ? (
        <p className="ento-vacio">Ningún registro en esas fechas.</p>
      ) : (
        <>
          <div className="ento-dos">
            <section className="ento-tarjeta" aria-labelledby="tray-carrera">
              <h2 id="tray-carrera">Cargos, comisiones y candidaturas</h2>
              {carrera.length === 0 ? (
                <p className="ento-vacio">Sin cargos, comisiones ni candidaturas registrados en esas fechas.</p>
              ) : (
                <ol className="ento-linea">
                  {carrera.map((r) => (
                    <li key={r.registro_id} data-tipo={r.tipo}>
                      <span className="ento-linea-fecha">{fechaRegistro(r.fecha, r.fecha_precision, formatearFecha)}</span>
                      <span className="ento-linea-texto">
                        <span className="enc-sub">{TIPO_TRAYECTORIA[r.tipo] ?? r.tipo}</span>
                        {r.descripcion}
                        {r.resultado && <span className="enc-sub">{r.resultado}</span>}
                      </span>
                    </li>
                  ))}
                </ol>
              )}
            </section>
            <section className="ento-tarjeta" aria-labelledby="tray-legislativa">
              <h2 id="tray-legislativa">Actividad legislativa</h2>
              {porAnio.length === 0 ? (
                <p className="ento-vacio">Sin actividad legislativa en esas fechas.</p>
              ) : (
                <>
                  <ul className="ento-anios">
                    {porAnio.map((x) => (
                      <li key={x.anio}>
                        <span className="ento-anio">{x.anio}</span>
                        <span className="ento-anio-pista" aria-hidden="true">
                          {x.cuenta.map((n, i) => (
                            <span key={LEGISLATIVO[i]} data-tipo={LEGISLATIVO[i]} style={{ width: `${(n / maxAnio) * 100}%` }} />
                          ))}
                        </span>
                        <span className="ento-anio-num">{LEGISLATIVO.map((k, i) => `${TIPO_TRAYECTORIA[k]}: ${x.cuenta[i]}`).join(" · ")}</span>
                      </li>
                    ))}
                  </ul>
                  {votos.length > 0 && (
                    <>
                      <h3>Sentido de sus {entero(votos.length)} votos</h3>
                      <span className="ento-votos" role="img" aria-label={sentidos.map(([k, n]) => `${SENTIDO_VOTO[k] ?? "Otro"} ${n}`).join(", ")}>
                        {sentidos.map(([k, n]) => (
                          <span key={k} data-voto={k} style={{ width: `${(n / votos.length) * 100}%` }} />
                        ))}
                      </span>
                      <p className="ent-conteos">
                        {sentidos.map(([k, n]) => (
                          <span key={k} className="ento-voto" data-voto={k}>
                            {SENTIDO_VOTO[k] ?? "Otro"}: {entero(n)} ({Math.round((n / votos.length) * 100)} %)
                          </span>
                        ))}
                      </p>
                    </>
                  )}
                </>
              )}
            </section>
          </div>

          <section className="ento-tarjeta" aria-labelledby="tray-registros">
            <h2 id="tray-registros">
              Registros por tema ({entero(visibles.length)}
              {visibles.length !== fechados.length ? ` de ${entero(fechados.length)}` : ""})
            </h2>
            <p className="ento-detalle">
              De más a menos registros; dentro de cada tema, del más reciente al más antiguo. El tema es el que da la fuente oficial (el SIL);
              si no lo trae, se asigna por las palabras del título con una regla editable, que es una agrupación mecánica, no un juicio (R11).
            </p>
            {temas.length === 0 && <p className="ento-vacio">Ningún registro con ese filtro.</p>}
            {temas.map(({ tema, origen, registros }) => (
              <details key={tema} className="enc-tarjeta ento-tema-plegable" open={temas.length === 1}>
                <summary>
                  <span className="enc-tarjeta-titulo">{nombreTema(tema)}</span>
                  <span className="ento-contador">{registros.length}</span>
                  {origen !== SIN_TEMA && <span className="ento-origen-tema" data-origen={origen}>{origen === "fuente" ? "tema de la fuente" : "tema por palabras"}</span>}
                  <span className="enc-sub">
                    {[...new Set(registros.map((r) => r.tipo))].map((k) => `${TIPO_TRAYECTORIA[k] ?? k}: ${registros.filter((r) => r.tipo === k).length}`).join(" · ")}
                  </span>
                </summary>
                <TablaRegistros registros={registros} nombre={nombreTema(tema)} />
              </details>
            ))}
          </section>
        </>
      )}
    </div>
  )
}

export function FilaCifra({
  c,
  cita,
  todas,
  compacta = false,
}: {
  c: Cifra
  cita: Cita | undefined
  todas: ReadonlyMap<string, Cifra>
  /** Dentro de un dicho: sin repetir la frase ni su fuente. */
  compacta?: boolean
}) {
  const estado = ESTADO_CIFRA[c.estado] ?? { icono: "•", texto: c.estado }
  const citado = c.valor_maximo ? `${numero(c.valor, c.unidad)} a ${numero(c.valor_maximo, c.unidad)}` : numero(c.valor, c.unidad)
  const liga = cita ? cita.enlace || cita.url : c.url
  const otras = c.inconsistente_con.map((k) => todas.get(k)).filter((x): x is Cifra => x !== undefined)
  return (
    <li className="ento-cifra" data-estado={c.estado}>
      <p className="ento-cifra-cab">
        <span className="ento-estado" data-estado={c.estado}>
          <span aria-hidden="true">{estado.icono}</span> {estado.texto}
        </span>
        <span className="enc-sub">{formatearFecha(c.fecha_cita)}</span>
        {c.medio_propio && <MedioPropio />}
      </p>
      <p className="ento-cifra-valor">
        <strong>{citado}</strong> {c.unidad}
        {c.periodo_referido && <span className="enc-sub">{`Periodo citado: ${c.periodo_referido}`}</span>}
      </p>
      {compacta ? null : cita ? (
        <blockquote className="ento-cita-texto">{cita.forma === "cita_directa" ? `«${cita.texto}»` : cita.texto}</blockquote>
      ) : (
        <p className="ento-cifra-texto">{c.indicador_texto.replaceAll("_", " ")}</p>
      )}
      {c.valor_oficial !== null && c.valor_oficial !== undefined && (
        <p className="ento-oficial-linea">
          Oficial comparable: <strong>{numero(c.valor_oficial, c.unidad)}</strong>
          {c.diferencia_relativa !== null && c.diferencia_relativa !== undefined && ` · diferencia ${numero(Number(c.diferencia_relativa) * 100)} %`}
          {c.fuente_oficial && ` · Fuente: ${c.fuente_oficial}`}
        </p>
      )}
      {/* El motivo explica por qué no hay valor oficial; si lo hay, no se muestra para no contradecirlo. */}
      {c.motivo && (c.valor_oficial === null || c.valor_oficial === undefined) && (
        <p className="enc-sub">Sin dato oficial para comparar: {MOTIVO[c.motivo] ?? c.motivo}</p>
      )}
      {c.marcas.map((m) => (
        <p key={m} className="enc-sub enc-ambar">
          {MARCA[m] ?? m}
        </p>
      ))}
      {otras.length > 0 && (
        <p className="ento-no-cuadra">
          No cuadra con lo que dijo{" "}
          {otras.map((o, i) => (
            <span key={o.cifra_id}>
              {i > 0 && "; "}
              el {formatearFecha(o.fecha_cita)}:{" "}
              <strong>{o.valor_maximo ? `${numero(o.valor, o.unidad)} a ${numero(o.valor_maximo, o.unidad)}` : numero(o.valor, o.unidad)}</strong>{" "}
              {o.unidad}
            </span>
          ))}
        </p>
      )}
      {!compacta && (
        <p className="ento-cita-meta">
          {cita ? `${cita.medio} · ${cita.localizador} · ` : ""}
          {c.estado_origen === "paquete" ? "Juicio del analista (paquete)" : "Calculado por VETA"}{" "}
          {liga && (
            <a href={liga} target="_blank" rel="noreferrer" className="enc-enlace">
              Ver de dónde salió
            </a>
          )}
        </p>
      )}
    </li>
  )
}

/** Un dicho con varias cifras: la frase y su fuente una vez, y cada cifra con su estado debajo. */
export function DichoExpuesto({ cifras, cita, todas }: { cifras: readonly Cifra[]; cita: Cita | undefined; todas: ReadonlyMap<string, Cifra> }) {
  const primera = cifras[0]
  if (!primera) return null
  const liga = cita ? cita.enlace || cita.url : primera.url
  return (
    <>
      {cita ? (
        <blockquote className="ento-cita-texto">{cita.forma === "cita_directa" ? `«${cita.texto}»` : cita.texto}</blockquote>
      ) : (
        <p className="ento-cifra-texto">{primera.indicador_texto.replaceAll("_", " ")}</p>
      )}
      <p className="ento-cita-meta">
        {cita ? `${cita.forma === "cita_directa" ? "Cita directa" : "Paráfrasis"} · ${cita.medio} · ${formatearFecha(cita.fecha)} · ${cita.localizador} ` : `${formatearFecha(primera.fecha_cita)} `}
        {liga && (
          <a href={liga} target="_blank" rel="noreferrer" className="enc-enlace">
            Ver de dónde salió
          </a>
        )}
      </p>
      <ul className="ento-cifras">
        {cifras.map((c) => (
          <FilaCifra key={c.cifra_id} c={c} cita={undefined} todas={todas} compacta />
        ))}
      </ul>
    </>
  )
}

const ORDEN_ESTADO = ["difiere", "inconsistente_consigo_mismo", "coincide", "por_verificar", "sin_fuente_oficial"]

export function Verificador({ cifras, porEstado, citas }: { cifras: Cifra[]; porEstado: Record<string, number>; citas: Record<string, Cita> }) {
  const [estado, setEstado] = useState("todas")
  const elegidas = estado === "todas" ? cifras : cifras.filter((c) => c.estado === estado)
  const { grupos, sinIndicador } = agruparCifras(elegidas)
  const todas = new Map(cifras.map((c) => [c.cifra_id, c]))
  const estados = [...ORDEN_ESTADO.filter((k) => porEstado[k]), ...Object.keys(porEstado).filter((k) => !ORDEN_ESTADO.includes(k))]
  return (
    <div className="conv">
      {cifras.length === 0 ? (
        <p className="ento-vacio">Este actor no tiene cifras citadas registradas.</p>
      ) : (
        <>
          <div className="ento-semaforo" role="group" aria-label="Filtrar por estado de la cifra">
            <button type="button" className="ento-luz" data-estado="todas" aria-pressed={estado === "todas"} onClick={() => setEstado("todas")}>
              <b>{entero(cifras.length)}</b>
              <span>Todas las cifras citadas</span>
            </button>
            {estados.map((k) => (
              <button key={k} type="button" className="ento-luz" data-estado={k} aria-pressed={estado === k} onClick={() => setEstado(estado === k ? "todas" : k)}>
                <b>{entero(porEstado[k] ?? 0)}</b>
                <span>
                  <span aria-hidden="true">{ESTADO_CIFRA[k]?.icono ?? "•"}</span> {ESTADO_CIFRA[k]?.texto ?? k}
                </span>
              </button>
            ))}
          </div>
          <p className="ento-nota">
            Cada cifra se compara solo con un valor oficial comparable en periodo, territorio y definición; si no lo hay, se dice por qué (R11).
            Elige un estado para ver solo esas cifras; cada tarjeta trae lo que dijo, el valor y de dónde salió.
          </p>
          {grupos.map((g) => (
            <section key={g.indicador} className="ento-tarjeta" aria-labelledby={`ent-${g.indicador}`}>
              <h2 id={`ent-${g.indicador}`}>
                {g.nombre} <span className="enc-sub">{plural2(g.cifras.length)}</span>
              </h2>
              {g.oficial ? (
                <div className="ento-oficial">
                  <p>
                    Valor oficial más reciente usado: <strong className="ento-oficial-cifra">{numero(g.oficial.valor)}</strong> ({g.oficial.periodo},
                    territorio {g.oficial.territorio})
                  </p>
                  <p className="enc-sub">
                    Fuente: {g.oficial.fuente}, {g.oficial.conjunto}. Corte {formatearFecha(g.oficial.fecha_corte)}; publicación{" "}
                    {formatearFecha(g.oficial.fecha_publicacion)}; metodología {g.oficial.metodologia}.
                  </p>
                </div>
              ) : (
                <p className="enc-ambar">Sin valor oficial cargado para este indicador.</p>
              )}
              <ul className="ento-cifras">
                {g.cifras.map((c) => (
                  <FilaCifra key={c.cifra_id} c={c} cita={citas[c.afirmacion_id]} todas={todas} />
                ))}
              </ul>
            </section>
          ))}
          {sinIndicador.length > 0 && (
            <section className="ento-tarjeta" aria-labelledby="ent-sin-fuente">
              <h2 id="ent-sin-fuente">Sin indicador oficial ligado ({sinIndicador.length})</h2>
              <ul className="ento-cifras">
                {sinIndicador.map((c) => (
                  <FilaCifra key={c.cifra_id} c={c} cita={citas[c.afirmacion_id]} todas={todas} />
                ))}
              </ul>
            </section>
          )}
          {elegidas.length === 0 && <p className="ento-vacio">Ninguna cifra con ese estado.</p>}
        </>
      )}
    </div>
  )
}

const plural2 = (n: number) => (n === 1 ? "1 cifra" : `${n} cifras`)
