/**
 * Piezas de las capas de la campaña (E4; UI-06 dentro del mapa único, decisión del 5 nov): leyendas,
 * piezas del panel, detalle de la ventana, tablas y formulario de escenarios; desde E11, la capa «Cobertura».
 * Reciben datos ya leídos.
 * Cada dato lleva junto sus marcas «estimado» e «incompleto»; toda capa dice que describe patrones
 * agregados y no es pronóstico ni encuesta (R10, R11).
 */
import { Dialog } from "radix-ui"
import { type FormEvent, type ReactNode, useState } from "react"

import { type Eleccion, etiquetaEleccion, formatearPorcentaje, nombreColumna } from "../electoral/formato"
import { esEscritorio } from "../territorial/Partes"
import { useAnclaje } from "../territorial/anclaje"
import { Icono } from "../territorial/Icono"
import { COLOR_SIN_DATO } from "../territorial/formato"
import { type Cobertura, type FilaCobertura, textoDias } from "../gira/datos"
import type { EscenarioNuevo } from "./datos"
import {
  type Categoria,
  COBERTURAS,
  coberturaDe,
  COMPONENTES,
  type Escenario,
  type FilaEscenario,
  formatearComponente,
  formatearIndice,
  formatearPuntos,
  formatearVotos,
  marcas,
  NOMBRE_COMPONENTE,
  type Prioridad,
  type Prioridades,
  type ResultadoEscenario,
  SEGMENTOS,
  type Segmento,
  type Segmentos,
  segmentoDe,
} from "./formato"

export const LEYENDA_ESCENARIO = "Escenario: no es pronóstico ni encuesta."

// ------------------------------------------------------------------------------------------- comunes

export function Marcas({ fila }: { fila: { estimado: boolean; incompleto: boolean } }) {
  const lista = marcas(fila)
  if (lista.length === 0) return null
  return (
    <span className="camp-marcas">
      {lista.map((m) => (
        <span key={m} className="camp-marca" title={m === "estimado" ? NOTA_ESTIMADO : NOTA_INCOMPLETO}>
          {m}
        </span>
      ))}
    </span>
  )
}

const NOTA_ESTIMADO = "Viene de 2021 por sección: se liga por número de sección al marco vigente (ADR-027)."
const NOTA_INCOMPLETO = "Le faltó al menos una de las elecciones de referencia de la campaña."

export function Nota({ children }: { children: ReactNode }) {
  return (
    <p className="camp-nota" role="note">
      <Icono nombre="info" tamano={15} /> {children}
    </p>
  )
}

export function Etiqueta({ categoria }: { categoria: Categoria | null }) {
  if (!categoria) return <span className="texto-2">Sin segmento</span>
  return (
    <span className="camp-etiqueta">
      <span aria-hidden="true" style={{ color: categoria.color }}>
        {categoria.icono}
      </span>{" "}
      {categoria.nombre}
    </span>
  )
}

function Pieza({ titulo, inicial = true, children }: { titulo: string; inicial?: boolean; children: ReactNode }) {
  const [abierta, setAbierta] = useState(inicial)
  const id = `camp-${titulo.replace(/\W+/g, "-").toLowerCase()}`
  return (
    <div className="terr-ambito elec-pieza">
      <button className="terr-ambito-boton" aria-expanded={abierta} aria-controls={id} onClick={() => setAbierta(!abierta)}>
        <span>{titulo}</span>
        <Icono nombre="flecha" tamano={14} />
      </button>
      <div id={id} hidden={!abierta} className="terr-ambito-cuerpo">
        {children}
      </div>
    </div>
  )
}

function Cifras({ filas }: { filas: [string, ReactNode][] }) {
  return (
    <dl className="camp-detalle">
      {filas.map(([dt, dd]) => (
        <div key={dt}>
          <dt>{dt}</dt>
          <dd>{dd}</dd>
        </div>
      ))}
    </dl>
  )
}

const nombreRival = (clave: string | null, eleccion: Eleccion | null) => (clave ? nombreColumna(clave, eleccion) : "—")

// ------------------------------------------------------------------------------------------- leyendas

interface PropsLeyenda {
  titulo: string
  subtitulo?: string
  muestras: { color: string; texto: string; icono?: string; trama?: boolean }[]
  sinDato?: string | null
  nota?: string | null
  fuente: string
}

export function LeyendaCapa({ titulo, subtitulo, muestras, sinDato, nota, fuente }: PropsLeyenda) {
  const [abierta, setAbierta] = useState(esEscritorio)
  return (
    <section className="terr-leyenda superficie" aria-label="Leyenda">
      <button className="terr-leyenda-cabeza" aria-expanded={abierta} aria-controls="camp-leyenda-cuerpo" onClick={() => setAbierta(!abierta)}>
        <strong>{titulo}</strong>
        <span className="terr-desplegar">
          <Icono nombre="abajo" tamano={16} />
        </span>
      </button>
      <div id="camp-leyenda-cuerpo" hidden={!abierta}>
        {subtitulo && <small>{subtitulo}</small>}
        <ul>
          {muestras.map((m) => (
            <li key={m.texto}>
              <span className="terr-muestra" data-trama={m.trama ? "si" : undefined} style={{ background: m.color }} aria-hidden="true" />
              {m.icono && <span aria-hidden="true">{m.icono} </span>}
              {m.texto}
            </li>
          ))}
          {sinDato && (
            <li>
              <span className="terr-muestra terr-muestra-vacia" style={{ background: COLOR_SIN_DATO }} aria-hidden="true" />
              {sinDato}
            </li>
          )}
        </ul>
        {nota && <p className="terr-sentido">{nota}</p>}
      </div>
      <p className="terr-fuente">{fuente}</p>
    </section>
  )
}

export const muestrasCategorias = (categorias: readonly Categoria[]) =>
  categorias.map((c) => ({ color: c.color, texto: `${c.nombre}: ${c.descripcion.toLowerCase()}`, icono: c.icono, trama: c.trama }))

// ------------------------------------------------------------------------------------------- segmentos

export function DetalleSegmento({ fila, eleccion }: { fila: Segmento; eleccion: Eleccion | null }) {
  return (
    <>
      <p>
        <Etiqueta categoria={segmentoDe(fila.segmento)} /> <Marcas fila={fila} />
      </p>
      <Cifras
        filas={[
          ["% de la campaña", formatearPorcentaje(fila.porcentaje_actual)],
          ["Mejor % histórico", formatearPorcentaje(fila.mejor_porcentaje_historico)],
          ["Primer rival", `${nombreRival(fila.primer_rival, eleccion)} (${formatearPorcentaje(fila.porcentaje_primer_rival)})`],
          ["Margen", formatearPuntos(fila.margen)],
          ["Votos perdidos", formatearVotos(fila.votos_perdidos)],
          ["Brecha para ganar", formatearVotos(fila.brecha_para_ganar)],
          ["Abstención", formatearVotos(fila.abstencion)],
          ["Elecciones usadas", String(fila.elecciones_usadas)],
        ]}
      />
    </>
  )
}

interface PropsSegmentos {
  datos: Segmentos
  /** La fila del municipio en el que se está (al ver sus secciones). */
  territorio: Segmento | null
  eleccion: Eleccion | null
}

export function PiezasSegmentos({ datos, territorio, eleccion }: PropsSegmentos) {
  const conteo = SEGMENTOS.map((s) => ({ s, n: datos.filas.filter((f) => f.segmento === s.clave).length }))
  const nivel = datos.nivel === "seccion" ? "secciones" : "municipios"
  return (
    <>
      <Nota>{datos.leyenda}</Nota>
      {territorio && (
        <Pieza titulo={`${territorio.nombre} en conjunto`}>
          <DetalleSegmento fila={territorio} eleccion={eleccion} />
        </Pieza>
      )}
      <Pieza titulo={`Cuántos ${nivel} hay en cada segmento`}>
        {datos.filas.length === 0 ? (
          <p className="texto-2">Todavía no hay segmentos calculados para esta campaña.</p>
        ) : (
          <ul className="camp-conteo">
            {conteo.map(({ s, n }) => (
              <li key={s.clave}>
                <Etiqueta categoria={s} />: <b>{n}</b> de {datos.filas.length}
              </li>
            ))}
          </ul>
        )}
      </Pieza>
      <Pieza titulo="Cómo se calcula" inicial={false}>
        <ul className="camp-notas">
          {SEGMENTOS.map((s) => (
            <li key={s.clave}>
              <b>{s.nombre}:</b> {s.descripcion.toLowerCase()}.
            </li>
          ))}
          <li>{datos.base_votos}</li>
          {datos.supuestos.map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ul>
      </Pieza>
    </>
  )
}

// ------------------------------------------------------------------------------------------- prioridad

export function DetallePrioridad({ fila, pesos }: { fila: Prioridad; pesos: Record<string, string> }) {
  const valores: Record<string, string | null> = {
    oportunidad: fila.oportunidad,
    peso_electoral: fila.peso_electoral,
    necesidad: fila.necesidad,
    deficit_atencion: fila.deficit_atencion,
    quejas: fila.quejas,
  }
  return (
    <>
      <p className="terr-ventana-valor">{formatearIndice(fila.indice)}</p>
      <p>
        <Marcas fila={fila} />
      </p>
      {fila.faltantes.length > 0 && (
        <p className="camp-aviso">
          <span aria-hidden="true">▲</span> Sin índice: falta {fila.faltantes.map((f) => NOMBRE_COMPONENTE[f] ?? f).join(" y ")}.
        </p>
      )}
      <Cifras
        filas={[
          ...COMPONENTES.map(({ clave, nombre }): [string, ReactNode] => [
            `${nombre} (peso ${pesos[clave] ?? "—"})`,
            <>
              {formatearComponente(valores[clave])}
              {clave === "oportunidad" && fila.segmento && <> · {segmentoDe(fila.segmento)?.nombre ?? fila.segmento}</>}
              {clave === "deficit_atencion" && fila.clasificacion_cobertura && <> · {fila.clasificacion_cobertura.replace(/_/g, " ")}</>}
              {clave === "quejas" && <> · {fila.quejas_documentos} documentos</>}
              {clave === "necesidad" && fila.necesidad_marcada && <> · faltan más de la mitad de sus indicadores</>}
            </>,
          ]),
          [
            "Afinidad temática (no suma al índice)",
            <>
              {formatearComponente(fila.afinidad_tematica)}
              {fila.debilidad && <> · debilidad</>}
            </>,
          ],
        ]}
      />
      {fila.temas_afinidad.length > 0 && (
        <p className="texto-2">
          Temas de mayor necesidad: {fila.temas_afinidad.join(", ")}. Con propuesta del candidato:{" "}
          {fila.temas_cubiertos.length > 0 ? fila.temas_cubiertos.join(", ") : "ninguno"}.
        </p>
      )}
    </>
  )
}

export function PiezasPrioridad({ datos }: { datos: Prioridades }) {
  const cobertura = datos.cobertura
  return (
    <>
      <Nota>{datos.leyenda}</Nota>
      {cobertura && !cobertura.suficiente && (
        <p className="camp-aviso" role="status">
          <span aria-hidden="true">▲</span> Base de cobertura insuficiente: {cobertura.documentos} documento(s) del candidato
          entre {cobertura.periodo_inicio} y {cobertura.periodo_fin}, de un mínimo de {cobertura.minimo}. El déficit de
          atención puede verse más alto de lo que es.
          {cobertura.aviso && <> {cobertura.aviso}</>}
        </p>
      )}
      <Pieza titulo="Pesos del índice">
        <ul className="camp-notas">
          {COMPONENTES.map(({ clave, nombre }) => (
            <li key={clave}>
              {nombre}: <b>{datos.pesos[clave] ?? "—"}</b>
            </li>
          ))}
        </ul>
        <p className="texto-2">Se cambian en la configuración electoral de la campaña (panel).</p>
      </Pieza>
      <Pieza titulo="Municipios por índice">
        {datos.filas.length === 0 ? (
          <p className="texto-2">Todavía no hay prioridad calculada para esta campaña.</p>
        ) : (
          <ol className="camp-ranking">
            {datos.filas.map((f) => (
              <li key={f.cvegeo}>
                <span>{f.nombre}</span> <b>{formatearIndice(f.indice)}</b> <Marcas fila={f} />
              </li>
            ))}
          </ol>
        )}
      </Pieza>
    </>
  )
}

// ------------------------------------------------------------------------------------------- cobertura

/**
 * Capa «Cobertura» (E11, sesión 4): la clase de cada municipio para el actor elegido (el candidato por omisión),
 * con la base de cálculo y los prioritarios sin visita. Es lo que publica la prensa, no la agenda de nadie.
 */
interface PropsCobertura {
  datos: Cobertura
  elegirActor: (actor: string) => void
  abrirGira?: () => void
  /** Al tocar un prioritario: el mapa lo enfoca y abre su ventana (C-13). */
  elegirMunicipio?: (cvegeo: string) => void
}

export function PiezasCobertura({ datos, elegirActor, abrirGira, elegirMunicipio }: PropsCobertura) {
  const conteo = COBERTURAS.map((c) => ({ c, n: datos.filas.filter((f) => f.clasificacion === c.clave).length }))
  // Clases presentes en la lista, para la clave de colores de abajo.
  const clasesEnLista = COBERTURAS.filter((c) => datos.prioritarios_sin_visita.some((p) => p.clasificacion === c.clave))
  return (
    <>
      <Nota>{datos.aviso}</Nota>
      <div className="camp-elegir">
        <label>
          <span>Actor</span>
          <select value={datos.actor.clave} onChange={(e) => elegirActor(e.target.value)}>
            {datos.actores.map((a) => (
              <option key={a.clave} value={a.clave}>
                {a.nombre}
                {a.es_candidato ? " (candidato)" : ""}
              </option>
            ))}
          </select>
        </label>
      </div>
      {datos.base && (
        <p className="texto-2">
          Base: {datos.base.documentos} documento(s) del {datos.base.periodo_inicio} al {datos.base.periodo_fin} (mínimo {datos.base.minimo}).
        </p>
      )}
      {datos.base?.aviso && (
        <p className="camp-aviso" role="status">
          <span aria-hidden="true">▲</span> {datos.base.aviso}
        </p>
      )}
      <Pieza titulo="Municipios por clase">
        <ul className="camp-conteo">
          {conteo.map(({ c, n }) => (
            <li key={c.clave}>
              <Etiqueta categoria={c} />: <b>{n}</b>
            </li>
          ))}
        </ul>
      </Pieza>
      <Pieza titulo="Prioritarios sin visita">
        {datos.prioritarios_sin_visita.length === 0 ? (
          <p className="texto-2">Todos los {datos.prioritarios_n} prioritarios tienen visita publicada en el periodo.</p>
        ) : (
          <>
            {/* Lista compacta con barra (C-13, maqueta aprobada el 13 nov): lugar, clase, nombre, índice 0-100. */}
            <ol className="camp-prioritarios" aria-label={`Prioritarios de la campaña sin visita de ${datos.actor.nombre}`}>
              {datos.prioritarios_sin_visita.map((p) => {
                const clase = coberturaDe(p.clasificacion)
                const indice = Math.max(0, Math.min(100, Number(p.indice) || 0))
                const contenido = (
                  <>
                    <span className="camp-prioritario-lugar">{p.lugar}</span>
                    <span className="camp-prioritario-punto" style={{ color: clase?.color ?? COLOR_SIN_DATO }} aria-hidden="true">
                      ●
                    </span>
                    <span className="camp-prioritario-nombre">
                      {p.municipio}
                      <small>
                        {clase?.nombre ?? "Sin clase"} · {textoDias(p.dias_desde_ultima)}
                        {p.ultima_visita_es_publicacion && " (fecha de la nota)"}
                      </small>
                    </span>
                    <span className="camp-prioritario-barra" aria-hidden="true">
                      <span style={{ width: `${indice}%` }} />
                    </span>
                    <b className="camp-prioritario-indice" aria-label={`índice ${formatearIndice(p.indice)}`}>
                      {formatearIndice(p.indice)}
                    </b>
                  </>
                )
                return (
                  <li key={p.cvegeo}>
                    {elegirMunicipio ? (
                      <button type="button" className="camp-prioritario" onClick={() => elegirMunicipio(p.cvegeo)}>
                        {contenido}
                      </button>
                    ) : (
                      <div className="camp-prioritario">{contenido}</div>
                    )}
                  </li>
                )
              })}
            </ol>
            {clasesEnLista.length > 0 && (
              <p className="camp-prioritarios-clave">
                {clasesEnLista.map((c) => (
                  <span key={c.clave}>
                    <span style={{ color: c.color }} aria-hidden="true">
                      ●
                    </span>{" "}
                    {c.nombre}
                  </span>
                ))}
                {elegirMunicipio && <span className="texto-2">Toca uno para verlo en el mapa</span>}
              </p>
            )}
          </>
        )}
      </Pieza>
      {abrirGira && (
        <button type="button" className="elec-volver elec-exportar" onClick={abrirGira}>
          Abrir Gira y cobertura
        </button>
      )}
    </>
  )
}

export function DetalleCobertura({ fila, actor }: { fila: FilaCobertura; actor: string }) {
  return (
    <Cifras
      filas={[
        ["Clase", <Etiqueta key="c" categoria={coberturaDe(fila.clasificacion)} />],
        ["Actor", actor],
        ["Lugar en la prioridad", fila.lugar === null ? "Sin índice" : `${fila.lugar} (índice ${formatearIndice(fila.indice)})`],
        ["Visitas en el periodo", `${fila.visitas}${fila.visitas_solo_medio_propio > 0 ? ` (${fila.visitas_solo_medio_propio} solo en medio propio)` : ""}`],
        ["Menciones", String(fila.menciones)],
        [
          "Última visita",
          fila.ultima_visita
            ? `${fila.ultima_visita}, ${textoDias(fila.dias_desde_ultima)}${fila.ultima_visita_es_publicacion ? " (fecha de la nota)" : ""}`
            : "Sin visita registrada",
        ],
      ]}
    />
  )
}

export function filasCobertura(filas: FilaCobertura[]) {
  return filas.map((f) => {
    const clase = coberturaDe(f.clasificacion)
    return {
      clave: f.cvegeo,
      celdas: [
        f.lugar === null ? "—" : String(f.lugar),
        f.municipio,
        clase ? `${clase.icono} ${clase.nombre}` : "Sin clase",
        String(f.visitas),
        String(f.visitas_solo_medio_propio),
        String(f.menciones),
        f.ultima_visita ? `${f.ultima_visita}${f.ultima_visita_es_publicacion ? " (fecha de la nota)" : ""}` : "Sin visita registrada",
        textoDias(f.dias_desde_ultima),
      ],
    }
  })
}
export const ENCABEZADOS_COBERTURA = [
  "Lugar",
  "Municipio",
  "Clase",
  "Visitas",
  "Solo en medio propio",
  "Menciones",
  "Última visita",
  "Días desde la última",
]

// ------------------------------------------------------------------------------------------- escenarios

interface PropsFormulario {
  elecciones: Eleccion[]
  eleccionInicial: Eleccion | null
  guardar: (nuevo: EscenarioNuevo) => Promise<string | null>
  cancelar: () => void
}

export function FormularioEscenario({ elecciones, eleccionInicial, guardar, cancelar }: PropsFormulario) {
  const [nombre, setNombre] = useState("")
  const [eleccionId, setEleccionId] = useState(eleccionInicial?.id ?? elecciones.at(-1)?.id ?? 0)
  const [partidos, setPartidos] = useState<string[]>([])
  const [transferencias, setTransferencias] = useState<Record<string, number>>({})
  const [reparto, setReparto] = useState<"" | "proporcional" | "iguales">("")
  const [supuestos, setSupuestos] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [guardando, setGuardando] = useState(false)
  const eleccion = elecciones.find((e) => e.id === eleccionId) ?? null

  const enviar = async (evento: FormEvent) => {
    evento.preventDefault()
    if (partidos.length === 0) return setError("Elige al menos un partido que se suma.")
    setGuardando(true)
    const problema = await guardar({
      nombre: nombre.trim(),
      eleccion_id: eleccionId,
      partidos,
      transferencias: Object.fromEntries(partidos.map((p) => [p, transferencias[p] ?? 100])),
      reparto: reparto === "" ? null : reparto,
      supuestos: supuestos.trim(),
    })
    setGuardando(false)
    setError(problema)
  }

  return (
    <form className="camp-formulario" onSubmit={enviar} aria-label="Nuevo escenario de alianza">
      <label>
        <span>Nombre del escenario</span>
        <input required maxLength={120} value={nombre} onChange={(e) => setNombre(e.target.value)} />
      </label>
      <label>
        <span>Elección de base</span>
        <select
          value={eleccionId}
          onChange={(e) => {
            setEleccionId(Number(e.target.value))
            setPartidos([])
          }}
        >
          {elecciones.map((e) => (
            <option key={e.id} value={e.id}>
              {etiquetaEleccion(e)}
            </option>
          ))}
        </select>
      </label>
      <fieldset>
        <legend>Partidos que se suman y cuánto de su voto se transfiere</legend>
        {eleccion?.partidos.map((p) => {
          const elegido = partidos.includes(p.clave)
          const valor = transferencias[p.clave] ?? 100
          return (
            <div key={p.clave} className="camp-partido">
              <label className="terr-opcion">
                <input
                  type="checkbox"
                  checked={elegido}
                  onChange={() => setPartidos(elegido ? partidos.filter((x) => x !== p.clave) : [...partidos, p.clave])}
                />
                <span>{p.nombre}</span>
              </label>
              {elegido && (
                <label className="camp-transferencia">
                  <span>Transferencia de {p.nombre}</span>
                  <input
                    type="range"
                    min={0}
                    max={100}
                    step={5}
                    value={valor}
                    onChange={(e) => setTransferencias({ ...transferencias, [p.clave]: Number(e.target.value) })}
                  />
                  <output>{valor} %</output>
                </label>
              )}
            </div>
          )
        })}
      </fieldset>
      <label>
        <span>Reparto de las combinaciones</span>
        <select value={reparto} onChange={(e) => setReparto(e.target.value as typeof reparto)}>
          <option value="">El de la campaña</option>
          <option value="proporcional">Proporcional</option>
          <option value="iguales">Partes iguales</option>
        </select>
      </label>
      <label>
        <span>Supuestos (qué se está suponiendo y por qué)</span>
        <textarea maxLength={2000} rows={3} value={supuestos} onChange={(e) => setSupuestos(e.target.value)} />
      </label>
      {error && (
        <p className="aviso aviso-critico" role="alert">
          {error}
        </p>
      )}
      <div className="camp-acciones">
        <button type="submit" className="camp-primario" disabled={guardando}>
          {guardando ? "Calculando…" : "Guardar y calcular"}
        </button>
        <button type="button" className="elec-volver" onClick={cancelar}>
          Cancelar
        </button>
      </div>
    </form>
  )
}

interface PropsEscenarios {
  escenarios: Escenario[]
  elegido: Escenario | null
  elegir: (id: number | null) => void
  resultado: ResultadoEscenario | null
  cargando: boolean
  elecciones: Eleccion[]
  formulario: ReactNode | null
  abrirFormulario: () => void
  nivel: string
}

export function PiezasEscenarios({ escenarios, elegido, elegir, resultado, cargando, elecciones, formulario, abrirFormulario, nivel }: PropsEscenarios) {
  const eleccion = elecciones.find((e) => e.id === elegido?.eleccion_id) ?? null
  return (
    <>
      <Nota>{resultado?.leyenda ?? LEYENDA_ESCENARIO}</Nota>
      {formulario ?? (
        <div className="camp-elegir">
          <label>
            <span>Escenario guardado</span>
            <select value={elegido?.id ?? ""} onChange={(e) => elegir(e.target.value === "" ? null : Number(e.target.value))}>
              <option value="">{escenarios.length === 0 ? "Todavía no hay escenarios" : "Elige un escenario"}</option>
              {escenarios.map((e) => (
                <option key={e.id} value={e.id}>
                  {e.nombre}
                </option>
              ))}
            </select>
          </label>
          <button className="camp-primario" onClick={abrirFormulario}>
            Nuevo escenario
          </button>
        </div>
      )}
      {!formulario && elegido && (
        <>
          {cargando && (
            <p className="texto-2" role="status">
              Calculando el escenario…
            </p>
          )}
          {resultado && (
            <p className="camp-marcador">
              Gana en <b>{resultado.marcador.gana}</b> de {resultado.marcador.gana + resultado.marcador.no_gana} {nivel}
            </p>
          )}
          <Pieza titulo="Supuestos del escenario">
            <ul className="camp-notas">
              <li>
                Elección de base: {eleccion ? etiquetaEleccion(eleccion) : elegido.eleccion_id}. Se suman:{" "}
                {elegido.partidos
                  .map((p) => `${nombreColumna(p, eleccion)} (${elegido.transferencias[p] ?? "100"} %)`)
                  .join(", ")}
                .
              </li>
              <li>Reparto de las combinaciones: {elegido.reparto === "iguales" ? "partes iguales" : "proporcional"}.</li>
              {elegido.rivales_usados.length > 0 && (
                <li>Rivales: {elegido.rivales_usados.map((r) => nombreColumna(r, eleccion)).join(", ")}.</li>
              )}
              {elegido.supuestos && <li>{elegido.supuestos}</li>}
            </ul>
          </Pieza>
        </>
      )}
    </>
  )
}

export function DetalleEscenario({ fila, eleccion }: { fila: FilaEscenario; eleccion: Eleccion | null }) {
  return (
    <>
      <p className="terr-ventana-valor">{fila.gana ? "✓ Gana" : "✕ No gana"}</p>
      <p>
        <Marcas fila={{ estimado: fila.estimado, incompleto: false }} />
      </p>
      <Cifras
        filas={[
          ["Votos de la alianza", formatearVotos(fila.votos_combinacion)],
          ["Primer rival", `${nombreRival(fila.primer_rival, eleccion)} (${formatearVotos(fila.votos_primer_rival)})`],
          ["Diferencia", formatearVotos(fila.margen_votos)],
        ]}
      />
    </>
  )
}

// --------------------------------------------------------------------------------------------- ventana

interface PropsVentana {
  ceja: string
  titulo: string
  punto: { x: number; y: number } | null
  cerrar: () => void
  verFicha?: () => void
  fuente: string
  children: ReactNode
}

export function VentanaCapa({ ceja, titulo, punto, cerrar, verFicha, fuente, children }: PropsVentana) {
  const { ref, estilo } = useAnclaje<HTMLElement>(punto)
  return (
    <section
      role="dialog"
      aria-label={titulo}
      ref={ref}
      className="terr-ventana superficie"
      data-anclada={punto !== null}
      style={estilo}
      onKeyDown={(e) => e.key === "Escape" && cerrar()}
    >
      <button className="terr-ventana-cerrar" aria-label="Cerrar" onClick={cerrar}>
        <Icono nombre="cerrar" tamano={16} />
      </button>
      <p className="terr-ventana-ceja">{ceja}</p>
      <h2>{titulo}</h2>
      {children}
      <p className="terr-fuente">{fuente}</p>
      {verFicha && (
        <button className="terr-ver-ficha" onClick={verFicha}>
          Ver ficha <Icono nombre="flecha" tamano={14} />
        </button>
      )}
    </section>
  )
}

// ------------------------------------------------------------------------------------------------ tabla

interface PropsTabla {
  abierta: boolean
  cerrar: () => void
  titulo: string
  encabezados: string[]
  filas: { clave: string; celdas: ReactNode[] }[]
}

export function TablaCapa({ abierta, cerrar, titulo, encabezados, filas }: PropsTabla) {
  return (
    <Dialog.Root open={abierta} onOpenChange={(abrir) => !abrir && cerrar()}>
      <Dialog.Portal>
        <Dialog.Overlay className="menu-fondo" />
        <Dialog.Content className="terr-tabla superficie" aria-describedby={undefined}>
          <Dialog.Title>Tabla del mapa</Dialog.Title>
          {/* Con el teclado se puede desplazar si no cabe (axe scrollable-region-focusable, 390 px). */}
          <div className="terr-tabla-desplazable" tabIndex={0} role="region" aria-label={`${titulo} (se desplaza a lo ancho)`}>
            <table>
              <caption>{titulo}</caption>
              <thead>
                <tr>
                  {encabezados.map((e) => (
                    <th key={e} scope="col">
                      {e}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {filas.map((f) => (
                  <tr key={f.clave}>
                    {f.celdas.map((c, i) => (
                      <td key={encabezados[i] ?? i}>{c}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Dialog.Close className="boton-cerrar">Cerrar tabla</Dialog.Close>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}

export function filasSegmentos(filas: Segmento[], eleccion: Eleccion | null) {
  return filas.map((f) => ({
    clave: f.clave,
    celdas: [
      f.nombre,
      <Etiqueta key="s" categoria={segmentoDe(f.segmento)} />,
      formatearPorcentaje(f.porcentaje_actual),
      `${nombreRival(f.primer_rival, eleccion)} (${formatearPorcentaje(f.porcentaje_primer_rival)})`,
      formatearPuntos(f.margen),
      formatearVotos(f.votos_perdidos),
      formatearVotos(f.brecha_para_ganar),
      formatearVotos(f.abstencion),
      marcas(f).join(", "),
    ],
  }))
}
export const ENCABEZADOS_SEGMENTOS = [
  "Territorio",
  "Segmento",
  "% campaña",
  "Primer rival",
  "Margen",
  "Votos perdidos",
  "Brecha",
  "Abstención",
  "Marcas",
]

export function filasPrioridad(filas: Prioridad[]) {
  return filas.map((f, i) => ({
    clave: f.cvegeo,
    celdas: [
      f.indice === null ? "—" : String(i + 1),
      f.nombre,
      formatearIndice(f.indice),
      formatearComponente(f.oportunidad),
      formatearComponente(f.peso_electoral),
      formatearComponente(f.necesidad) + (f.necesidad_marcada ? " (pocos indicadores)" : ""),
      formatearComponente(f.deficit_atencion),
      formatearComponente(f.quejas),
      formatearComponente(f.afinidad_tematica),
      [...marcas(f), ...f.faltantes.map((x) => `falta ${NOMBRE_COMPONENTE[x] ?? x}`)].join(", "),
    ],
  }))
}
export const ENCABEZADOS_PRIORIDAD = [
  "Lugar",
  "Municipio",
  "Índice",
  "Oportunidad",
  "Peso electoral",
  "Necesidad",
  "Déficit de atención",
  "Quejas publicadas",
  "Afinidad temática",
  "Marcas",
]

export function filasEscenario(filas: FilaEscenario[], eleccion: Eleccion | null) {
  return filas.map((f) => ({
    clave: f.clave,
    celdas: [
      f.nombre,
      f.gana ? "✓ Gana" : "✕ No gana",
      formatearVotos(f.votos_combinacion),
      `${nombreRival(f.primer_rival, eleccion)} (${formatearVotos(f.votos_primer_rival)})`,
      formatearVotos(f.margen_votos),
      f.estimado ? "estimado" : "",
    ],
  }))
}
export const ENCABEZADOS_ESCENARIO = ["Territorio", "Resultado", "Votos de la alianza", "Primer rival", "Diferencia", "Marcas"]
