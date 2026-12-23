/**
 * Piezas de la vista territorial (guía de diseño, 3 nov): menú flotante, panel de ámbitos, botones de la
 * derecha, buscador, leyenda, ventana del municipio, tabla equivalente y acerca de las fuentes. Todas
 * reciben datos ya leídos; el estado vive en VistaTerritorial.
 */
import { Dialog, Popover } from "radix-ui"
import { type ReactNode, useEffect, useRef, useState } from "react"

import { Navegacion } from "../componentes/comunes/Navegacion"
import { useAnclaje } from "./anclaje"
import { NOTA_APROXIMADO } from "./aproximado"
import type { CapaMapaBase } from "../mapa/manifiesto"
import type { AmbitoMenu, MapaIndicador, TerritorioEncontrado } from "./datos"
import { COLOR_SIN_DATO, etiquetasLeyenda, filasTabla, formatearFecha, formatearValor, textoSentido } from "./formato"
import { Icono, type NombreIcono } from "./Icono"

type Propiedades = MapaIndicador["features"][number]["properties"]

export const esEscritorio = () => window.matchMedia?.("(min-width: 768px)").matches ?? true

// ------------------------------------------------------------------------------------------- menú

interface PropsMenu {
  navegar: (ruta: string) => void
  titulo?: string
  actual?: string
}

export function MenuFlotante({ navegar, titulo = "Inteligencia territorial", actual = "/territorial" }: PropsMenu) {
  const [abierto, setAbierto] = useState(false)
  return (
    <Popover.Root open={abierto} onOpenChange={setAbierto}>
      <div className="terr-menu superficie">
        <Popover.Trigger className="terr-menu-boton" aria-label="Abrir menú">
          <Icono nombre={abierto ? "cerrar" : "menu"} />
        </Popover.Trigger>
        <span className="marca-corta" aria-hidden="true">
          veta<b>.</b>
        </span>
        <span className="terr-menu-titulo">{titulo}</span>
      </div>
      <Popover.Portal>
        <Popover.Content className="terr-menu-lista superficie" align="start" sideOffset={8}>
          <Navegacion
            actual={actual}
            navegar={(ruta) => {
              setAbierto(false)
              navegar(ruta)
            }}
          />
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  )
}

// ---------------------------------------------------------------------------------- capas del mapa

/** Las cinco capas del mapa único (decisión del 5 nov). */
export type CapaMapa = "indicadores" | "resultados" | "demanda" | "segmentos" | "prioridad" | "escenarios" | "cobertura"

const GRUPOS_DE_CAPAS: { titulo: string; capas: { clave: CapaMapa; nombre: string }[] }[] = [
  {
    titulo: "Datos públicos",
    capas: [
      { clave: "indicadores", nombre: "Indicadores" },
      { clave: "resultados", nombre: "Resultados" },
      { clave: "demanda", nombre: "Lo que se pide" },
    ],
  },
  {
    titulo: "De la campaña",
    capas: [
      { clave: "segmentos", nombre: "Segmentos" },
      { clave: "prioridad", nombre: "Prioridad" },
      { clave: "escenarios", nombre: "Escenarios" },
      { clave: "cobertura", nombre: "Cobertura" },
    ],
  },
]

interface PropsCapas {
  capa: CapaMapa
  elegir: (capa: CapaMapa) => void
  /** Nombre de la campaña cuando la capa es de la campaña (RT-05); null en las públicas. */
  campana: string | null
}

/**
 * «Ver en el mapa» en dos listas desplegables (C-20, 13 nov 2026): «Datos públicos» y «De la campaña». Abre
 * desplegada la lista de la capa elegida; la otra muestra su nombre y, si la capa está ahí, cuál es.
 */
export function SelectorCapa({ capa, elegir, campana }: PropsCapas) {
  const grupoActual = GRUPOS_DE_CAPAS.find((g) => g.capas.some((c) => c.clave === capa))?.titulo ?? null
  const [abiertos, setAbiertos] = useState<Record<string, boolean>>(() =>
    Object.fromEntries(GRUPOS_DE_CAPAS.map((g) => [g.titulo, g.titulo === grupoActual])),
  )
  return (
    <fieldset className="terr-capas superficie">
      <legend>Ver en el mapa</legend>
      {GRUPOS_DE_CAPAS.map((g, i) => {
        const abierto = abiertos[g.titulo] ?? false
        const elegida = g.capas.find((c) => c.clave === capa)
        const id = `terr-capas-grupo-${i}`
        return (
          <div key={g.titulo} className="terr-capas-grupo" data-abierto={abierto}>
            <button
              type="button"
              className="terr-capas-cabeza"
              aria-expanded={abierto}
              aria-controls={id}
              onClick={() => setAbiertos({ ...abiertos, [g.titulo]: !abierto })}
            >
              <span>{g.titulo}</span>
              {!abierto && elegida && <b>{elegida.nombre}</b>}
              <Icono nombre="abajo" tamano={14} />
            </button>
            <div id={id} role="group" aria-label={g.titulo} hidden={!abierto}>
              {g.capas.map((c) => (
                <label key={c.clave} className="terr-capa" data-activa={capa === c.clave}>
                  <input type="radio" name="capa-mapa" checked={capa === c.clave} onChange={() => elegir(c.clave)} />
                  <span>{c.nombre}</span>
                </label>
              ))}
            </div>
          </div>
        )
      })}
      {campana && (
        <p className="terr-campana">
          Campaña: <b>{campana}</b>
        </p>
      )}
    </fieldset>
  )
}

// ------------------------------------------------------------------------------------ ámbitos

type IndicadorMenu = AmbitoMenu["temas"][number]["indicadores"][number]
export type Coincidencia = { ambito: AmbitoMenu; tema: string; indicador: IndicadorMenu }

const sinAcentos = (texto: string) => texto.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase().trim()

/**
 * Buscador de indicadores (C-10): cada palabra debe aparecer en el nombre del indicador, de su tema o de su
 * ámbito, sin distinguir acentos ni mayúsculas. Primero los que lo traen en el nombre del indicador.
 */
export function buscarIndicadores(ambitos: AmbitoMenu[], texto: string, limite = 8): Coincidencia[] {
  const consulta = sinAcentos(texto)
  if (consulta === "") return []
  const palabras = consulta.split(/\s+/)
  const todas = ambitos.flatMap((ambito) =>
    ambito.temas.flatMap((tema) =>
      tema.indicadores
        .filter((i) => {
          const donde = sinAcentos(`${i.nombre} ${tema.nombre} ${ambito.nombre}`)
          return palabras.every((p) => donde.includes(p))
        })
        .map((indicador) => ({ ambito, tema: tema.nombre, indicador })),
    ),
  )
  const enNombre = (c: Coincidencia) => (sinAcentos(c.indicador.nombre).includes(consulta) ? 0 : 1)
  return todas.sort((a, b) => enNombre(a) - enNombre(b)).slice(0, limite)
}

interface PropsPanel {
  ambitos: AmbitoMenu[] | null
  error: boolean
  indicador: string | null
  elegir: (clave: string) => void
  abierto: boolean
  alternar: () => void
  /** Con una ficha abierta, el panel la muestra en lugar de los ámbitos (y se ensancha). */
  ficha: { contenido: ReactNode; volver: () => void; textoVolver?: string } | null
}

export function PanelAmbitos({ ambitos, error, indicador, elegir, abierto, alternar, ficha }: PropsPanel) {
  const delIndicador = ambitos?.find((a) => a.temas.some((t) => t.indicadores.some((i) => i.clave === indicador)))
  const [expandido, setExpandido] = useState<string | null>(delIndicador?.clave ?? null)
  const ambitoAbierto = expandido ?? delIndicador?.clave ?? null
  const [busqueda, setBusqueda] = useState("")
  const coincidencias = ambitos ? buscarIndicadores(ambitos, busqueda) : []
  // Indicador al que hay que bajar en cuanto su ámbito se pinte abierto (C-10).
  const destino = useRef<string | null>(null)

  useEffect(() => {
    if (destino.current === null) return
    const opcion = document.getElementById(`indicador-${destino.current}`)
    destino.current = null
    opcion?.scrollIntoView?.({ block: "center", behavior: "smooth" })
    opcion?.querySelector("input")?.focus({ preventScroll: true })
  })

  const irA = ({ ambito, indicador: i }: Coincidencia) => {
    setBusqueda("")
    setExpandido(ambito.clave)
    if (i.en_mapa) elegir(i.clave)
    destino.current = i.clave
  }

  return (
    <section
      className="terr-panel superficie"
      aria-labelledby="terr-panel-titulo"
      data-abierto={abierto}
      data-ficha={ficha !== null}
    >
      <button className="terr-panel-cabeza" aria-expanded={abierto} aria-controls="terr-panel-cuerpo" onClick={alternar}>
        <Icono nombre="capas" />
        <span>
          <strong id="terr-panel-titulo">{ficha ? "Ficha" : "Ámbitos"}</strong>
          <small>{ficha ? "Las cifras del territorio, por ámbito" : "Elige un indicador para colorear el mapa"}</small>
        </span>
        <span className="terr-desplegar">
          <Icono nombre="abajo" />
        </span>
      </button>
      <div id="terr-panel-cuerpo" className="terr-panel-cuerpo" hidden={!abierto}>
        {ficha && (
          <>
            <button className="terr-volver" onClick={ficha.volver}>
              <span aria-hidden="true">←</span> {ficha.textoVolver ?? "Volver a ámbitos"}
            </button>
            {ficha.contenido}
          </>
        )}
        {!ficha && error && <p className="aviso aviso-critico">No se pudieron leer los indicadores.</p>}
        {!ficha && !ambitos && !error && <p className="texto-2">Cargando indicadores…</p>}
        {!ficha && ambitos && (
          <div className="terr-panel-busqueda" role="search">
            <Icono nombre="buscar" tamano={16} />
            <label htmlFor="terr-buscar-indicador" className="sr-only">
              Indicador
            </label>
            <input
              id="terr-buscar-indicador"
              type="search"
              placeholder="Busca un indicador o un ámbito…"
              autoComplete="off"
              value={busqueda}
              onChange={(e) => setBusqueda(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Escape") setBusqueda("")
                const primera = coincidencias[0]
                if (e.key === "Enter" && primera) irA(primera)
              }}
            />
          </div>
        )}
        {!ficha && busqueda.trim() !== "" && (
          <ul className="terr-resultados terr-resultados-indicador" aria-label="Indicadores encontrados">
            {coincidencias.length === 0 && <li className="texto-2">Sin coincidencias.</li>}
            {coincidencias.map((c) => (
              <li key={c.indicador.clave}>
                <button onClick={() => irA(c)}>
                  <span>{c.indicador.nombre}</span>
                  <small>
                    {c.ambito.nombre} · {c.tema}
                    {!c.indicador.con_datos && " · sin datos"}
                  </small>
                </button>
              </li>
            ))}
          </ul>
        )}
        {!ficha && busqueda.trim() === "" && ambitos?.map((ambito) => {
          const activo = ambito.temas.some((t) => t.indicadores.some((i) => i.clave === indicador))
          const visible = ambitoAbierto === ambito.clave
          return (
            <div key={ambito.clave} className="terr-ambito">
              <button
                className="terr-ambito-boton"
                aria-expanded={visible}
                aria-controls={`ambito-${ambito.clave}`}
                onClick={() => setExpandido(visible ? "" : ambito.clave)}
              >
                <span>{ambito.nombre}</span>
                {activo && <span className="terr-punto" aria-label="(indicador en el mapa)" />}
                <Icono nombre="flecha" tamano={14} />
              </button>
              <div id={`ambito-${ambito.clave}`} hidden={!visible} className="terr-ambito-cuerpo">
                {ambito.temas.map((tema) => (
                  <fieldset key={tema.clave}>
                    <legend>{tema.nombre}</legend>
                    {tema.indicadores.map((i) => (
                      <label key={i.clave} id={`indicador-${i.clave}`} className="terr-opcion" title={i.definicion}>
                        <input
                          type="radio"
                          name="indicador-mapa"
                          checked={indicador === i.clave}
                          disabled={!i.en_mapa}
                          onChange={() => elegir(i.clave)}
                        />
                        <span>{i.nombre}</span>
                        {!i.con_datos && <small>sin datos</small>}
                      </label>
                    ))}
                  </fieldset>
                ))}
              </div>
            </div>
          )
        })}
      </div>
    </section>
  )
}

// ---------------------------------------------------------------------------------- herramientas

interface Boton {
  icono: NombreIcono
  etiqueta: string
  accion: () => void
  presionado?: boolean
  desactivado?: boolean
}

export function Herramientas({ botones }: { botones: Boton[] }) {
  return (
    <div className="terr-herramientas" role="toolbar" aria-label="Herramientas del mapa" aria-orientation="vertical">
      {botones.map((b) => (
        <button
          key={b.etiqueta}
          className="superficie"
          aria-label={b.etiqueta}
          title={b.etiqueta}
          aria-pressed={b.presionado}
          disabled={b.desactivado}
          onClick={b.accion}
        >
          <Icono nombre={b.icono} />
        </button>
      ))}
    </div>
  )
}

// ---------------------------------------------------------------------------------------- buscador

interface PropsBuscador {
  texto: string
  cambiar: (texto: string) => void
  resultados: TerritorioEncontrado[]
  elegir: (t: TerritorioEncontrado) => void
  cerrar: () => void
}

export function Buscador({ texto, cambiar, resultados, elegir, cerrar }: PropsBuscador) {
  return (
    <section className="terr-buscador superficie" aria-label="Búsqueda de municipios">
      <div className="terr-buscador-campo">
        <Icono nombre="buscar" />
        <label htmlFor="terr-buscar" className="sr-only">
          Municipio
        </label>
        <input
          id="terr-buscar"
          type="search"
          autoFocus
          placeholder="Busca un municipio o una clave…"
          value={texto}
          onChange={(e) => cambiar(e.target.value)}
          onKeyDown={(e) => e.key === "Escape" && cerrar()}
        />
        <button aria-label="Cerrar búsqueda" onClick={cerrar}>
          <Icono nombre="cerrar" tamano={16} />
        </button>
      </div>
      {texto.trim() !== "" && (
        <ul className="terr-resultados">
          {resultados.length === 0 && <li className="texto-2">Sin coincidencias.</li>}
          {resultados.map((t) => (
            <li key={t.cvegeo}>
              <button onClick={() => elegir(t)}>{t.nombre}</button>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

// ------------------------------------------------------------------------------------------ leyenda

export function Leyenda({ mapa, colores }: { mapa: MapaIndicador; colores: string[] }) {
  const { indicador, leyenda, fuente, periodo, fecha_corte, valor_estatal } = mapa.metadatos
  const etiquetas = etiquetasLeyenda(leyenda, indicador.unidad)
  const haySinDato = mapa.features.some((f) => f.properties.valor === null)
  const sentido = textoSentido(indicador.sentido)
  const [abierta, setAbierta] = useState(esEscritorio)
  return (
    <section className="terr-leyenda superficie" aria-label="Leyenda">
      <button
        className="terr-leyenda-cabeza"
        aria-expanded={abierta}
        aria-controls="terr-leyenda-cuerpo"
        onClick={() => setAbierta(!abierta)}
      >
        <strong>{indicador.nombre}</strong>
        <span className="terr-desplegar">
          <Icono nombre="abajo" tamano={16} />
        </span>
      </button>
      <div id="terr-leyenda-cuerpo" hidden={!abierta}>
        {indicador.denominador && <small>Base: {indicador.denominador}</small>}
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
            Sin dato
          </li>
        )}
      </ul>
        {sentido && <p className="terr-sentido">{sentido}</p>}
        {valor_estatal !== null && (
          <p>
            Zacatecas: <b>{formatearValor(valor_estatal, indicador.unidad)}</b>
          </p>
        )}
      </div>
      <p className="terr-fuente">
        Fuente: {fuente ?? "sin fuente"} · {periodo} · corte {formatearFecha(fecha_corte)}
      </p>
    </section>
  )
}

// ------------------------------------------------------------------------------- ventana municipio

interface PropsVentana {
  nombre: string
  propiedades: Propiedades | null
  mapa: MapaIndicador | null
  punto: { x: number; y: number } | null
  cerrar: () => void
  verFicha: () => void
  /** «≈ 12,300 viviendas» (C-07); null si el indicador no tiene total. */
  aproximado?: string | null
}

export function VentanaMunicipio({ nombre, propiedades, mapa, punto, cerrar, verFicha, aproximado = null }: PropsVentana) {
  const meta = mapa?.metadatos
  const nombresMarcas = new Map(meta?.marcas.map((m) => [m.clave, m.nombre]))
  const { ref, estilo } = useAnclaje<HTMLElement>(punto)
  return (
    <section
      role="dialog"
      aria-label={nombre}
      ref={ref}
      className="terr-ventana superficie"
      data-anclada={punto !== null}
      style={estilo}
      onKeyDown={(e) => e.key === "Escape" && cerrar()}
    >
      <button className="terr-ventana-cerrar" aria-label="Cerrar" onClick={cerrar}>
        <Icono nombre="cerrar" tamano={16} />
      </button>
      <p className="terr-ventana-ceja">MUNICIPIO · ZACATECAS</p>
      <h2>{nombre}</h2>
      {meta && propiedades && (
        <>
          <p className="terr-ventana-indicador">{meta.indicador.nombre}</p>
          <p className="terr-ventana-valor">{formatearValor(propiedades.valor, meta.indicador.unidad)}</p>
          {aproximado && (
            <p className="terr-aproximado" title={NOTA_APROXIMADO}>
              {aproximado}
            </p>
          )}
          {propiedades.lugar_estatal !== null && (
            <p>
              Lugar {propiedades.lugar_estatal} de {propiedades.total_lugares}
              {textoSentido(meta.indicador.sentido) && (
                <span className="texto-2"> · {textoSentido(meta.indicador.sentido)}</span>
              )}
            </p>
          )}
          {propiedades.marcas.length > 0 && (
            <ul className="terr-marcas">
              {propiedades.marcas.map((m) => (
                <li key={m}>
                  <span aria-hidden="true">▲</span> {nombresMarcas.get(m) ?? m}
                </li>
              ))}
            </ul>
          )}
          <p className="terr-fuente">
            Fuente: {meta.fuente ?? "sin fuente"} · {meta.metodologia_version} · corte {formatearFecha(meta.fecha_corte)}
          </p>
        </>
      )}
      <button className="terr-ver-ficha" onClick={verFicha}>
        Ver ficha <Icono nombre="flecha" tamano={14} />
      </button>
    </section>
  )
}

// ---------------------------------------------------------------------------------------------- tabla

export function TablaMunicipios({ mapa, abierta, cerrar }: { mapa: MapaIndicador; abierta: boolean; cerrar: () => void }) {
  const { indicador, fuente, periodo, fecha_corte, marcas } = mapa.metadatos
  const nombres = new Map(marcas.map((m) => [m.clave, m.nombre]))
  return (
    <Dialog.Root open={abierta} onOpenChange={(abrir) => !abrir && cerrar()}>
      <Dialog.Portal>
        <Dialog.Overlay className="menu-fondo" />
        <Dialog.Content className="terr-tabla superficie" aria-describedby={undefined}>
          <Dialog.Title>Tabla del mapa</Dialog.Title>
          <div className="terr-tabla-desplazable">
            <table>
              <caption>
                {indicador.nombre} · Fuente: {fuente ?? "sin fuente"}, {periodo}, corte {formatearFecha(fecha_corte)}
              </caption>
              <thead>
                <tr>
                  <th scope="col">Municipio</th>
                  <th scope="col">Valor</th>
                  <th scope="col">Lugar</th>
                  <th scope="col">Marcas</th>
                </tr>
              </thead>
              <tbody>
                {filasTabla(mapa.features.map((f) => f.properties)).map((p) => (
                  <tr key={p.cvegeo}>
                    <td>{p.nombre}</td>
                    <td>{formatearValor(p.valor, indicador.unidad)}</td>
                    <td>{p.lugar_estatal === null ? "—" : `${p.lugar_estatal} de ${p.total_lugares}`}</td>
                    <td>{p.marcas.map((m) => nombres.get(m) ?? m).join("; ")}</td>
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

// ------------------------------------------------------------------------------- acerca de las fuentes

interface PropsAcerca {
  mapa: MapaIndicador | null
  capas: CapaMapaBase[]
}

export function AcercaDelMapa({ mapa, capas }: PropsAcerca) {
  const meta = mapa?.metadatos
  return (
    <Dialog.Root>
      <Dialog.Trigger className="terr-acerca superficie">
        <Icono nombre="info" tamano={15} /> Acerca del mapa y las fuentes
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="menu-fondo" />
        <Dialog.Content className="terr-tabla superficie" aria-describedby={undefined}>
          <Dialog.Title>Un mapa, con sus fuentes</Dialog.Title>
          {meta ? (
            <section>
              <h3>Indicador</h3>
              <p>
                <b>{meta.indicador.nombre}</b>. {meta.indicador.definicion}
              </p>
              <p>
                Fuente: {meta.fuente ?? "sin fuente"} · metodología {meta.metodologia_version ?? "—"} · periodo {meta.periodo} ·
                corte {formatearFecha(meta.fecha_corte)}
              </p>
              {meta.nota_metodologia && <p className="texto-2">{meta.nota_metodologia}</p>}
              <p className="texto-2">
                Colores en quintiles: cada color reúne a una quinta parte de los municipios con dato. Describe
                patrones del municipio en conjunto, no de las personas.
              </p>
            </section>
          ) : (
            <p>No hay un indicador en el mapa.</p>
          )}
          <section>
            <h3>Mapa base</h3>
            {capas.length === 0 && <p>El mapa base aún no está preparado.</p>}
            <ul>
              {capas.map((c) => (
                <li key={c.archivo}>
                  <b>{c.fuente}</b>. {c.licencia}.
                </li>
              ))}
            </ul>
          </section>
          <Dialog.Close className="boton-cerrar">Cerrar</Dialog.Close>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
