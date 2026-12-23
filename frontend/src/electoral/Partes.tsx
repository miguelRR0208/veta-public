/**
 * Piezas de la pantalla electoral (UI-06; guía de diseño, 4 nov): selector de elección y partido, resumen del
 * territorio, matriz partido × elección, fuerza territorial (por partido o por actor), ventana de la zona,
 * leyenda y tabla equivalente. Reciben datos ya leídos; el estado vive en `capa.tsx`.
 */
import { Dialog } from "radix-ui"
import { lazy, type ReactNode, Suspense, useState } from "react"

import { esEscritorio } from "../territorial/Partes"
import { useAnclaje } from "../territorial/anclaje"
import { Icono } from "../territorial/Icono"
import { COLOR_SIN_DATO } from "../territorial/formato"
import type { Actor, Fuerza, MapaElectoral, ResultadoTerritorio } from "./datos"
import { MEDIDAS, type Medida, nombreMedida } from "./medidas"
import { datosFuerza, datosMatriz, type DatosMini } from "./minigraficas"
import {
  columnasMatriz,
  type Eleccion,
  etiquetaEleccion,
  etiquetasLeyenda,
  formatearEntero,
  formatearMargen,
  formatearPorcentaje,
  nombreColumna,
  ordenarPor,
  type Resumen,
} from "./formato"

// ECharts se descarga solo cuando se despliega una pieza con gráfica (C-11).
const GraficaMini = lazy(() => import("./GraficaMini"))

function Mini({ datos }: { datos: DatosMini | null }) {
  if (!datos) return null
  return (
    <Suspense fallback={<p className="texto-2" role="status">Cargando la gráfica…</p>}>
      <GraficaMini datos={datos} />
    </Suspense>
  )
}

const NOTA_ESTIMADO =
  "Estimado: 2021 se votó con otra cartografía; cada sección se liga por su número a la del marco vigente."

// ------------------------------------------------------------------------------------------ selector

interface PropsSelector {
  elecciones: Eleccion[]
  eleccion: Eleccion | null
  elegirEleccion: (id: number) => void
  partido: string | null
  elegirPartido: (clave: string) => void
  municipio: { clave: string; nombre: string } | null
  volver: () => void
  verFicha?: () => void
  /** Qué se ve en el mapa (C-23); sin esto, solo el porcentaje de un partido. */
  medida?: Medida
  elegirMedida?: (medida: Medida) => void
}

/**
 * Migas de dónde se está (C-18, 13 nov 2026): «Zacatecas» o «Zacatecas › Fresnillo · secciones». En el estado,
 * una pista dice que al tocar un municipio se baja a sus secciones; dentro de un municipio, «Zacatecas» vuelve
 * al estado y «Ver ficha» abre la del municipio.
 */
export function RutaMunicipio({
  municipio,
  volver,
  verFicha,
  pista = true,
}: {
  municipio: { clave: string; nombre: string } | null
  volver: () => void
  verFicha?: () => void
  /** En el estado: la pista «toca un municipio para ver sus secciones». */
  pista?: boolean
}) {
  return (
    <nav className="elec-migas" aria-label="Dónde estás en el mapa">
      <ol>
        <li>
          {municipio ? (
            <button type="button" className="elec-miga" onClick={volver} aria-label="Volver al estado (Zacatecas)">
              <span aria-hidden="true">←</span> Zacatecas
            </button>
          ) : (
            <span className="elec-miga-actual" aria-current="location">
              Zacatecas · municipios
            </span>
          )}
        </li>
        {municipio && (
          <li>
            <span className="elec-miga-actual" aria-current="location">
              {municipio.nombre} · secciones
            </span>
          </li>
        )}
      </ol>
      {!municipio && pista && (
        <p className="elec-pista">
          <Icono nombre="flecha" tamano={14} /> Toca un municipio para ver sus secciones
        </p>
      )}
      {municipio && verFicha && (
        <button type="button" className="elec-volver" onClick={verFicha}>
          Ver ficha de {municipio.nombre}
        </button>
      )}
    </nav>
  )
}

export function Selector({
  elecciones,
  eleccion,
  elegirEleccion,
  partido,
  elegirPartido,
  municipio,
  volver,
  verFicha,
  medida = "partido",
  elegirMedida,
}: PropsSelector) {
  const opciones = eleccion ? [...eleccion.partidos.map((p) => p.clave), ...eleccion.independientes] : []
  return (
    <section className="elec-selector elec-selector-incrustado" aria-label="Qué se muestra en el mapa">
      <label>
        <span>Elección</span>
        <select value={eleccion?.id ?? ""} onChange={(e) => elegirEleccion(Number(e.target.value))}>
          {elecciones.map((e) => (
            <option key={e.id} value={e.id}>
              {etiquetaEleccion(e)}
            </option>
          ))}
        </select>
      </label>
      {elegirMedida && (
        <label>
          <span>Qué ver</span>
          <select value={medida} onChange={(e) => elegirMedida(e.target.value as Medida)}>
            {MEDIDAS.map((m) => (
              <option key={m.clave} value={m.clave}>
                {nombreMedida(m.clave, eleccion)}
              </option>
            ))}
          </select>
        </label>
      )}
      {medida === "partido" && (
      <label>
        <span>Partido</span>
        <select value={partido ?? ""} onChange={(e) => elegirPartido(e.target.value)} disabled={opciones.length === 0}>
          {partido === null && <option value="">Elige un partido</option>}
          {opciones.map((clave) => (
            <option key={clave} value={clave}>
              {nombreColumna(clave, eleccion)}
            </option>
          ))}
        </select>
      </label>
      )}
      <RutaMunicipio municipio={municipio} volver={volver} verFicha={verFicha} />
    </section>
  )
}

// ---------------------------------------------------------------------------------------------- panel

interface PropsPanel {
  titulo: string
  subtitulo?: string
  abierto: boolean
  alternar: () => void
  children: ReactNode
}

export function PanelElectoral({
  titulo,
  subtitulo = "Resumen, matriz partido × elección y fuerza territorial",
  abierto,
  alternar,
  children,
}: PropsPanel) {
  return (
    <section className="terr-panel superficie elec-panel" aria-labelledby="elec-panel-titulo" data-abierto={abierto}>
      <button className="terr-panel-cabeza" aria-expanded={abierto} aria-controls="elec-panel-cuerpo" onClick={alternar}>
        <Icono nombre="tabla" />
        <span>
          <strong id="elec-panel-titulo">{titulo}</strong>
          <small>{subtitulo}</small>
        </span>
        <span className="terr-desplegar">
          <Icono nombre="abajo" />
        </span>
      </button>
      <div id="elec-panel-cuerpo" className="terr-panel-cuerpo" hidden={!abierto}>
        {children}
      </div>
    </section>
  )
}

function Pieza({ titulo, inicial = true, children }: { titulo: string; inicial?: boolean; children: ReactNode }) {
  const [abierta, setAbierta] = useState(inicial)
  const id = `pieza-${titulo.replace(/\W+/g, "-").toLowerCase()}`
  return (
    <div className="terr-ambito elec-pieza">
      <button className="terr-ambito-boton" aria-expanded={abierta} aria-controls={id} onClick={() => setAbierta(!abierta)}>
        <span>{titulo}</span>
        <Icono nombre="flecha" tamano={14} />
      </button>
      <div id={id} hidden={!abierta} className="terr-ambito-cuerpo">
        {abierta && children}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------------------------- resumen

function Avisos({ resumen }: { resumen: Resumen }) {
  const avisos = [
    resumen.anuladas > 0 && `${resumen.anuladas} casilla(s) anulada(s) por el tribunal: sin votos y fuera de la participación`,
    resumen.marcadas > 0 && `${resumen.marcadas} casilla(s) con marca de calidad (sumas que no cuadran o celdas ilegibles)`,
    resumen.actas_rp > 0 && `${resumen.actas_rp} acta(s) de representación proporcional, fuera de estos resultados`,
    resumen.estimado && NOTA_ESTIMADO,
  ].filter((a): a is string => typeof a === "string")
  if (avisos.length === 0) return null
  return (
    <ul className="terr-marcas">
      {avisos.map((a) => (
        <li key={a}>
          <span aria-hidden="true">▲</span> {a}
        </li>
      ))}
    </ul>
  )
}

export function ResumenTerritorio({ resultado, eleccion }: { resultado: ResultadoTerritorio; eleccion: Eleccion | null }) {
  const fila = resultado.elecciones.find((e) => e.eleccion.id === eleccion?.id)
  const resumen = fila?.resumen
  return (
    <Pieza titulo="Resumen del territorio">
      {!resumen || !eleccion ? (
        <p className="texto-2">Sin casillas de esta elección en {resultado.nombre}.</p>
      ) : (
        <>
          <dl className="elec-cifras">
            <div>
              <dt>Votos</dt>
              <dd>{formatearEntero(resumen.total_votos)}</dd>
            </div>
            <div>
              <dt>Participación</dt>
              <dd>{resumen.participacion === null ? "Sin lista nominal" : formatearPorcentaje(resumen.participacion)}</dd>
            </div>
            {resumen.lista_nominal ? (
              <div>
                <dt>Lista nominal</dt>
                <dd>{formatearEntero(resumen.lista_nominal)}</dd>
              </div>
            ) : null}
            <div>
              <dt>Casillas</dt>
              <dd>{formatearEntero(resumen.casillas)}</dd>
            </div>
          </dl>
          {resumen.primero && (
            <p>
              Primer lugar: <b>{nombreColumna(resumen.primero, eleccion)}</b> ({formatearPorcentaje(resumen.porcentajes[resumen.primero])})
              {resumen.segundo && (
                <>
                  ; segundo: <b>{nombreColumna(resumen.segundo, eleccion)}</b>, a {formatearMargen(resumen.margen)}
                </>
              )}
              .
            </p>
          )}
          <Avisos resumen={resumen} />
          <p className="terr-fuente">
            Fuente: {eleccion.fuente}, cómputo de {etiquetaEleccion(eleccion)} (jornada {eleccion.fecha_jornada}). Describe el
            resultado publicado: no es una encuesta ni una predicción.
          </p>
        </>
      )}
    </Pieza>
  )
}

// ----------------------------------------------------------------------------------------------- matriz

/**
 * Plegada por omisión (C-11). Al desplegarla: la gráfica de la candidatura elegida y, plegada, la tabla con todas
 * las elecciones.
 */
export function Matriz({ resultado, eleccion }: { resultado: ResultadoTerritorio; eleccion: Eleccion | null }) {
  const resumenes = resultado.elecciones.map((e) => e.resumen)
  const columnas = columnasMatriz(resumenes)
  const ultima = resultado.elecciones.at(-1)?.eleccion ?? null
  const hayEstimado = resultado.elecciones.some((e) => e.resumen?.estimado)
  const mini = datosMatriz(resultado, eleccion)
  return (
    <Pieza titulo="Matriz partido × elección" inicial={false}>
      <Mini datos={mini} />
      <details className="elec-detalle">
        <summary>Ver la tabla de todas las elecciones</summary>
      <div className="terr-tabla-desplazable elec-desplazable" tabIndex={0} role="region" aria-label="Matriz partido × elección">
        <table className="elec-matriz">
          <caption>
            {resultado.nombre}: porcentaje de la votación total por partido, con las coaliciones repartidas
            {hayEstimado && " · * estimado"}
          </caption>
          <thead>
            <tr>
              <th scope="col">Partido</th>
              {resultado.elecciones.map(({ eleccion, resumen }) => (
                <th scope="col" key={eleccion.id}>
                  {etiquetaEleccion(eleccion)}
                  {resumen?.estimado && "*"}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {columnas.map((clave) => (
              <tr key={clave}>
                <th scope="row">{nombreColumna(clave, ultima)}</th>
                {resultado.elecciones.map(({ eleccion, resumen }) => (
                  <td key={eleccion.id}>{resumen ? formatearPorcentaje(resumen.porcentajes[clave]) : "—"}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      </details>
      {hayEstimado && <p className="terr-fuente">* {NOTA_ESTIMADO}</p>}
    </Pieza>
  )
}

// ------------------------------------------------------------------------------------------------ fuerza

interface PropsFuerza {
  fuerza: Fuerza | null
  cargando: boolean
  modo: "partido" | "actor"
  cambiarModo: (modo: "partido" | "actor") => void
  actores: Actor[]
  actor: string | null
  elegirActor: (clave: string) => void
  partidoNombre: string | null
  /** La elección del mapa: la gráfica compara solo las de su mismo cargo (C-11). */
  eleccion: Eleccion | null
}

export function FuerzaTerritorial({ fuerza, cargando, modo, cambiarModo, actores, actor, elegirActor, partidoNombre, eleccion }: PropsFuerza) {
  const mini = fuerza ? datosFuerza(fuerza, eleccion, partidoNombre) : null
  const [orden, setOrden] = useState<{ columna: string; descendente: boolean }>({ columna: "promedio", descendente: true })
  const elecciones = fuerza?.elecciones ?? []
  const filas = fuerza
    ? ordenarPor(
        fuerza.municipios,
        (f) => (orden.columna === "promedio" ? f.promedio : f.valores[orden.columna]),
        orden.descendente,
      )
    : []
  const encabezado = (columna: string, texto: string) => {
    const activo = orden.columna === columna
    return (
      <th key={columna} scope="col" aria-sort={activo ? (orden.descendente ? "descending" : "ascending") : "none"}>
        <button onClick={() => setOrden({ columna, descendente: activo ? !orden.descendente : true })}>{texto}</button>
      </th>
    )
  }
  return (
    <Pieza titulo="Fuerza territorial" inicial={false}>
      <div className="elec-modo" role="radiogroup" aria-label="Fuerza por">
        {(["partido", "actor"] as const).map((m) => (
          <label key={m}>
            <input type="radio" name="fuerza-modo" checked={modo === m} onChange={() => cambiarModo(m)} />
            {m === "partido" ? `Partido${partidoNombre ? ` (${partidoNombre})` : ""}` : "Actor"}
          </label>
        ))}
      </div>
      {modo === "actor" && (
        <label className="elec-actor">
          <span>Actor</span>
          <select value={actor ?? ""} onChange={(e) => elegirActor(e.target.value)}>
            <option value="">{actores.length ? "Elige un actor" : "Sin candidaturas importadas"}</option>
            {actores.map((a) => (
              <option key={a.clave} value={a.clave}>
                {a.nombre}
              </option>
            ))}
          </select>
        </label>
      )}
      {cargando && <p className="texto-2" role="status">Cargando…</p>}
      {fuerza && modo === "partido" && <Mini datos={mini} />}
      {fuerza && modo === "partido" && (
        <details className="elec-detalle">
          <summary>Ver la tabla de los 58 municipios</summary>
        <div className="terr-tabla-desplazable elec-desplazable" tabIndex={0} role="region" aria-label="Fuerza territorial por municipio">
          <table className="elec-fuerza">
            <caption>
              Porcentaje de {partidoNombre ?? "el partido"} por municipio en cada elección y promedio simple de las elecciones
              donde compitió
            </caption>
            <thead>
              <tr>
                <th scope="col">Municipio</th>
                {elecciones.map((e) => encabezado(String(e.id), etiquetaEleccion(e)))}
                {encabezado("promedio", "Promedio")}
              </tr>
            </thead>
            <tbody>
              {filas.map((f) => (
                <tr key={f.cvegeo}>
                  <th scope="row">{f.nombre}</th>
                  {elecciones.map((e) => (
                    <td key={e.id} data-etiqueta={etiquetaEleccion(e)}>
                      {formatearPorcentaje(f.valores[String(e.id)])}
                    </td>
                  ))}
                  <td data-etiqueta="Promedio">{formatearPorcentaje(f.promedio)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        </details>
      )}
      {fuerza && modo === "actor" && (
        <ul className="elec-candidaturas">
          {fuerza.candidaturas.length === 0 && <li className="texto-2">Sin candidaturas de este actor.</li>}
          {fuerza.candidaturas.map((c) => (
            <li key={`${c.eleccion.id}-${c.demarcacion_clave}-${c.nombre_candidatura}`}>
              <strong>{etiquetaEleccion(c.eleccion)}</strong> · {c.demarcacion_nombre}: {formatearPorcentaje(c.porcentaje)}
              {c.primero && <span className="elec-insignia"> ✓ Primer lugar</span>}
              <small>
                {" "}
                ({c.columnas.map((k) => nombreColumna(k, c.eleccion)).join(", ")})
              </small>
            </li>
          ))}
        </ul>
      )}
    </Pieza>
  )
}

// ---------------------------------------------------------------------------------------------- ventana

type Zona = MapaElectoral["features"][number]["properties"]

interface PropsVentana {
  zona: Zona
  mapa: MapaElectoral
  punto: { x: number; y: number } | null
  cerrar: () => void
  /** «PRI · PAN · PRD, 50.3 %» (C-23); null si no se pidió o no hay votos. */
  planilla?: string | null
}

export function VentanaZona({ zona, mapa, punto, cerrar, planilla = null }: PropsVentana) {
  const { eleccion, partido } = mapa.metadatos
  const resumen = zona.resumen
  const { ref, estilo } = useAnclaje<HTMLElement>(punto)
  return (
    <section
      role="dialog"
      aria-label={zona.nombre}
      ref={ref}
      className="terr-ventana superficie"
      data-anclada={punto !== null}
      style={estilo}
      onKeyDown={(e) => e.key === "Escape" && cerrar()}
    >
      <button className="terr-ventana-cerrar" aria-label="Cerrar" onClick={cerrar}>
        <Icono nombre="cerrar" tamano={16} />
      </button>
      <p className="terr-ventana-ceja">{etiquetaEleccion(eleccion).toUpperCase()}</p>
      <h2>{zona.nombre}</h2>
      <p className="terr-ventana-indicador">{partido.map((p) => nombreColumna(p, eleccion)).join(" + ")}</p>
      <p className="terr-ventana-valor">{formatearPorcentaje(zona.valor)}</p>
      {resumen ? (
        <>
          {resumen.primero && (
            <p>
              Primero: {nombreColumna(resumen.primero, eleccion)}
              {resumen.segundo && `; segundo: ${nombreColumna(resumen.segundo, eleccion)}, a ${formatearMargen(resumen.margen)}`}
            </p>
          )}
          {planilla && (
            <p>
              Planilla más votada: <b>{planilla}</b>
            </p>
          )}
          <p className="texto-2">
            {formatearEntero(resumen.total_votos)} votos
            {resumen.lista_nominal ? ` de ${formatearEntero(resumen.lista_nominal)} en la lista nominal` : ""} ·{" "}
            {resumen.participacion === null ? "sin lista nominal" : `participación ${formatearPorcentaje(resumen.participacion)}`}
          </p>
          <Avisos resumen={resumen} />
        </>
      ) : (
        <p className="texto-2">Sin casillas de esta elección.</p>
      )}
      <p className="terr-fuente">Fuente: {eleccion.fuente}, cómputos por casilla</p>
    </section>
  )
}

// ---------------------------------------------------------------------------------------------- leyenda

export function LeyendaElectoral({ mapa, colores }: { mapa: MapaElectoral; colores: string[] }) {
  const { eleccion, partido, leyenda, nota } = mapa.metadatos
  const etiquetas = etiquetasLeyenda(leyenda)
  const haySinDato = mapa.features.some((f) => f.properties.valor === null)
  const [abierta, setAbierta] = useState(esEscritorio)
  return (
    <section className="terr-leyenda superficie" aria-label="Leyenda">
      <button className="terr-leyenda-cabeza" aria-expanded={abierta} aria-controls="elec-leyenda-cuerpo" onClick={() => setAbierta(!abierta)}>
        <strong>% de {partido.map((p) => nombreColumna(p, eleccion)).join(" + ")}</strong>
        <span className="terr-desplegar">
          <Icono nombre="abajo" tamano={16} />
        </span>
      </button>
      <div id="elec-leyenda-cuerpo" hidden={!abierta}>
        <small>De la votación total, con las coaliciones repartidas</small>
        <ul>
          {etiquetas.map((texto, i) => (
            <li key={texto}>
              <span className="terr-muestra" style={{ background: colores[i] }} aria-hidden="true" />
              {texto}
            </li>
          ))}
          {haySinDato && (
            <li>
              <span className="terr-muestra terr-muestra-vacia" style={{ background: COLOR_SIN_DATO }} aria-hidden="true" />
              No compitió o sin casillas
            </li>
          )}
        </ul>
        {nota && <p className="terr-sentido">{nota}</p>}
        {mapa.metadatos.nivel === "municipio" && <p className="elec-pista">Toca un municipio para ver sus secciones.</p>}
      </div>
      <p className="terr-fuente">
        Fuente: {eleccion.fuente} · cómputo de {etiquetaEleccion(eleccion)}
      </p>
    </section>
  )
}

// ------------------------------------------------------------------------------------------------ tabla

export function TablaZonas({ mapa, abierta, cerrar }: { mapa: MapaElectoral; abierta: boolean; cerrar: () => void }) {
  const { eleccion, partido, nivel } = mapa.metadatos
  const filas = ordenarPor(mapa.features.map((f) => f.properties), (p) => p.valor, true)
  return (
    <Dialog.Root open={abierta} onOpenChange={(abrir) => !abrir && cerrar()}>
      <Dialog.Portal>
        <Dialog.Overlay className="menu-fondo" />
        <Dialog.Content className="terr-tabla superficie" aria-describedby={undefined}>
          <Dialog.Title>Tabla del mapa</Dialog.Title>
          <div className="terr-tabla-desplazable">
            <table>
              <caption>
                % de {partido.map((p) => nombreColumna(p, eleccion)).join(" + ")} por {nivel === "seccion" ? "sección" : "municipio"} ·{" "}
                {etiquetaEleccion(eleccion)} · Fuente: {eleccion.fuente}
              </caption>
              <thead>
                <tr>
                  <th scope="col">{nivel === "seccion" ? "Sección" : "Municipio"}</th>
                  <th scope="col">Porcentaje</th>
                  <th scope="col">Primer lugar</th>
                </tr>
              </thead>
              <tbody>
                {filas.map((p) => (
                  <tr key={p.clave}>
                    <td>{p.nombre}</td>
                    <td>{formatearPorcentaje(p.valor)}</td>
                    <td>{p.resumen?.primero ? nombreColumna(p.resumen.primero, eleccion) : "—"}</td>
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

