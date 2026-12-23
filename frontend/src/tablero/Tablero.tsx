/**
 * Tablero de Panorama (dic 2026): datos públicos oficiales agregados, en gráficas, en tres modos.
 *
 * 1. **Un municipio**: sus indicadores por ámbito; se eligen en el panel (1 por tema por omisión) y se dibujan al
 *    pulsar «Ver gráficas», hasta 12 a la vez.
 * 2. **Comparar municipios**: de 2 a 4 municipios, o uno contra el estado (integra el comparador, UI-05).
 * 3. **Todos los municipios por indicador**: los 58 en barras o en mosaico, con un municipio a resaltar.
 *
 * No depende de la campaña: son los mismos datos del mapa y la ficha. Describe, no juzga (R11); no es una encuesta
 * ni habla de personas (R10). Lo usa el operador y lo puede ver el candidato en su teléfono (RT-17).
 */
import { useCallback, useMemo, useState } from "react"

import type { crearCliente } from "../api/cliente"
import { useComparar, useFicha, useIndicadores } from "../territorial/datos"
import { formatearFecha, formatearValor } from "../territorial/formato"
import { Combo } from "./Combo"
import {
  type AmbitoPanel,
  ENTIDAD,
  LETRAS,
  MAX_COMPARAR,
  mismaSeleccion,
  MUNICIPIO_INICIAL,
  panelDeFicha,
  panelDeMenu,
  POBLACION,
  textoLugar,
  TOPE_GRAFICAS,
  unoPorTema,
  useIndicadoresMunicipales,
  useIndicadorMunicipios,
  useMunicipios,
  useSeries,
} from "./datos"
import { ModoComparar } from "./ModoComparar"
import { ModoMunicipio } from "./ModoMunicipio"
import { ModoTodos } from "./ModoTodos"
import { Panel, textoBoton } from "./Panel"
import "./tablero.css"

type Api = ReturnType<typeof crearCliente>
type Modo = "municipio" | "comparar" | "todos"

const MODOS: { clave: Modo; texto: string }[] = [
  { clave: "municipio", texto: "Un municipio" },
  { clave: "comparar", texto: "Comparar municipios" },
  { clave: "todos", texto: "Todos los municipios por indicador" },
]

/** Los primeros de cada tema, sin pasar del tope. */
const porOmision = (ambitos: AmbitoPanel[]) => unoPorTema(ambitos).slice(0, TOPE_GRAFICAS)

export function Tablero({ api, campanaId = null }: { api: Api; campanaId?: number | null }) {
  const [modo, setModo] = useState<Modo>("municipio")
  const [municipio, setMunicipio] = useState(MUNICIPIO_INICIAL)
  const [panelAbierto, setPanelAbierto] = useState(false)
  const cerrarPanel = useCallback(() => setPanelAbierto(false), [])
  // «Un municipio»: lo elegido y lo dibujado se recuerdan por ámbito.
  const [ambitoElegido, setAmbito] = useState<string | null>(null)
  const [seleccionA, setSeleccionA] = useState<Record<string, string[]>>({})
  const [dibujadosA, setDibujadosA] = useState<Record<string, string[]>>({})
  // «Comparar»
  const [comparados, setComparados] = useState<string[]>([MUNICIPIO_INICIAL])
  const [conEstado, setConEstado] = useState(true)
  const [seleccionC, setSeleccionC] = useState<string[] | null>(null)
  const [dibujadosC, setDibujadosC] = useState<string[] | null>(null)
  // «Todos los municipios»
  const [indicadorB, setIndicadorB] = useState<string | null>(null)

  const municipios = useMunicipios(api)
  const lista = useMemo(() => (municipios.estado === "listo" ? municipios.datos : []), [municipios])
  const nombreDe = (cvegeo: string) => (cvegeo === ENTIDAD ? "Zacatecas (estado)" : (lista.find((m) => m.cvegeo === cvegeo)?.nombre ?? cvegeo))
  const ficha = useFicha(api, municipio)
  const menu = useIndicadores(api, campanaId)
  const municipales = useIndicadoresMunicipales(api)

  // ---------------------------------------------------------------------------- un municipio
  const ambitosA = useMemo(() => (ficha?.estado === "listo" ? panelDeFicha(ficha.datos.ambitos) : []), [ficha])
  const cifras = useMemo(
    () =>
      new Map(
        ficha?.estado === "listo"
          ? ficha.datos.ambitos.flatMap((a) => a.temas.flatMap((t) => t.cifras.map((c) => [c.indicador.clave, { cifra: c, tema: t.nombre }] as const)))
          : [],
      ),
    [ficha],
  )
  const ambito = ambitosA.some((a) => a.clave === ambitoElegido) ? ambitoElegido : (ambitosA[0]?.clave ?? null)
  const ambitoActual = ambitosA.filter((a) => a.clave === ambito)
  const seleccionAmbito = ambito ? (seleccionA[ambito] ?? porOmision(ambitoActual)) : []
  const dibujadosAmbito = ambito ? (dibujadosA[ambito] ?? null) : null
  const series = useSeries(api, municipio, modo === "municipio" ? dibujadosAmbito : null)

  // ---------------------------------------------------------------------------- comparar
  const ambitosMenu = useMemo(
    () => (menu.estado === "listo" && municipales.estado !== "cargando" ? panelDeMenu(menu.datos, municipales.estado === "listo" ? new Set(municipales.datos) : null) : []),
    [menu, municipales],
  )
  const seleccionComparar = seleccionC ?? porOmision(ambitosMenu.slice(0, 1))
  const territorios = [...comparados.map((c) => ({ cvegeo: c, nombre: nombreDe(c) })), ...(conEstado ? [{ cvegeo: ENTIDAD, nombre: "Zacatecas (estado)" }] : [])]
  const comparacion = useComparar(
    api,
    modo === "comparar" && dibujadosC ? territorios.map((t) => t.cvegeo) : [],
    dibujadosC,
  )

  // ---------------------------------------------------------------------------- todos
  const primerIndicador = ambitosMenu.find((a) => a.clave !== "poblacion")?.temas[0]?.indicadores[0]?.clave ?? ambitosMenu[0]?.temas[0]?.indicadores[0]?.clave ?? null
  const indicador = indicadorB ?? primerIndicador
  const datosB = useIndicadorMunicipios(api, modo === "todos" ? indicador : null)

  const cambiarModo = (m: Modo) => {
    setModo(m)
    setPanelAbierto(false)
  }
  // «Ver los 58» de una tarjeta: el mismo indicador en «Todos los municipios», con el municipio resaltado.
  const verLos58 = (clave: string) => {
    setIndicadorB(clave)
    cambiarModo("todos")
    document.getElementById("tablero")?.scrollIntoView?.({ block: "start" })
  }

  // ---------------------------------------------------------------------------- portada
  const poblacion = cifras.get(POBLACION)?.cifra
  const fichaPortada =
    modo === "municipio" ? (
      <>
        <p className="tab-et">Población</p>
        <p className="tab-n">{poblacion ? formatearValor(poblacion.valor, "personas") : ficha?.estado === "listo" ? "Sin dato" : "…"}</p>
        <p className="tab-u">
          habitantes en {nombreDe(municipio)}
          <small>
            {poblacion
              ? `${textoLugar(poblacion.lugar_estatal, poblacion.total_lugares) ?? ""}${poblacion.periodo ? ` · ${poblacion.periodo}` : ""}`
              : ficha?.estado === "listo"
                ? "La ficha no trae la población de este municipio."
                : "Leyendo la ficha…"}
          </small>
        </p>
        {poblacion && (
          <div className="tab-lg">
            <span>
              <b>Zacatecas:</b> {formatearValor(poblacion.valor_estatal, "personas")} habitantes
            </span>
            <span>
              <b>Fuente:</b> {poblacion.fuente ?? "sin fuente"}, corte {formatearFecha(poblacion.fecha_corte)}
            </span>
          </div>
        )}
      </>
    ) : modo === "comparar" ? (
      <>
        <p className="tab-et">Territorios que se comparan</p>
        <p className="tab-n">{territorios.length}</p>
        <p className="tab-u">{territorios.length === 1 ? "territorio" : "territorios"}</p>
        <div className="tab-lg">
          {territorios.map((t, i) => (
            <span key={t.cvegeo}>
              <b>{t.cvegeo === ENTIDAD ? "Estado" : LETRAS[i]}</b> {t.nombre}
            </span>
          ))}
        </div>
      </>
    ) : datosB?.estado === "listo" ? (
      (() => {
        const d = datosB.datos
        const ordenados = d.municipios.filter((m) => m.valor !== null).sort((a, b) => Number(b.valor) - Number(a.valor))
        return (
          <>
            <p className="tab-et">{d.indicador.nombre}</p>
            <p className="tab-n">{formatearValor(d.valor_estatal, d.indicador.unidad)}</p>
            <p className="tab-u">
              valor de Zacatecas<small>periodo {d.periodo ?? "sin periodo"}</small>
            </p>
            {ordenados.length > 0 && (
              <div className="tab-lg">
                <span>
                  <b>Valor más alto:</b> {ordenados[0]?.nombre}, {formatearValor(ordenados[0]?.valor, d.indicador.unidad)}
                </span>
                <span>
                  <b>Valor más bajo:</b> {ordenados.at(-1)?.nombre}, {formatearValor(ordenados.at(-1)?.valor, d.indicador.unidad)}
                </span>
              </div>
            )}
          </>
        )
      })()
    ) : (
      <p className="tab-et">Leyendo el indicador…</p>
    )

  // ---------------------------------------------------------------------------- panel
  const nSeleccion = modo === "municipio" ? seleccionAmbito.length : modo === "comparar" ? seleccionComparar.length : indicador ? 1 : 0
  const puedeVerA = seleccionAmbito.length > 0 && seleccionAmbito.length <= TOPE_GRAFICAS && !mismaSeleccion(dibujadosAmbito, seleccionAmbito)
  const puedeVerC = seleccionComparar.length > 0 && seleccionComparar.length <= TOPE_GRAFICAS && !mismaSeleccion(dibujadosC, seleccionComparar)
  const verA = () => ambito && setDibujadosA((d) => ({ ...d, [ambito]: seleccionAmbito }))
  const verC = () => setDibujadosC(seleccionComparar)
  const nombreAmbito = ambitosA.find((a) => a.clave === ambito)?.nombre ?? ""

  const panel =
    modo === "municipio" ? (
      <Panel
        tipo="varios"
        titulo={nombreAmbito || "Indicadores"}
        subtitulo={`${nombreDe(municipio)}: elige qué graficar (1 por tema por omisión; hasta ${TOPE_GRAFICAS}).`}
        ambitos={ambitoActual}
        soloTemas
        seleccion={seleccionAmbito}
        cambiar={(s) => ambito && setSeleccionA((x) => ({ ...x, [ambito]: s }))}
        dibujados={dibujadosAmbito}
        ver={verA}
        abierto={panelAbierto}
        cerrar={cerrarPanel}
      />
    ) : modo === "comparar" ? (
      <Panel
        tipo="varios"
        titulo="Indicadores"
        subtitulo={`Por ámbito y tema; hasta ${TOPE_GRAFICAS} a la vez.`}
        ambitos={ambitosMenu}
        seleccion={seleccionComparar}
        cambiar={setSeleccionC}
        dibujados={dibujadosC}
        ver={verC}
        abierto={panelAbierto}
        cerrar={cerrarPanel}
      />
    ) : (
      <Panel
        tipo="uno"
        titulo="Indicador"
        subtitulo="Elige uno para ver los 58 municipios."
        ambitos={ambitosMenu}
        seleccion={indicador}
        cambiar={(c) => {
          setIndicadorB(c)
          setPanelAbierto(false)
        }}
        abierto={panelAbierto}
        cerrar={cerrarPanel}
      />
    )

  return (
    <section className="tab" id="tablero" aria-labelledby="tab-titulo">
      <div className="tab-portada">
        <div className="tab-p-rejilla">
          <div>
            <p className="tab-rotulo">Datos públicos oficiales, agregados</p>
            <h2 id="tab-titulo">Tablero</h2>
            <p className="tab-bajada">Mira un municipio, compara varios o recorre los 58 por indicador.</p>
            <div className="tab-modos" role="group" aria-label="Modo del tablero">
              {MODOS.map((m) => (
                <button key={m.clave} type="button" aria-pressed={modo === m.clave} onClick={() => cambiarModo(m.clave)}>
                  {m.texto}
                </button>
              ))}
            </div>
            {modo === "municipio" && (
              <div className="tab-ctl">
                <Combo etiqueta="Municipio" municipios={lista} valor={municipio} elegir={setMunicipio} placeholder="Busca entre los 58 municipios" />
              </div>
            )}
            {modo === "comparar" && (
              <div className="tab-ctl">
                <span className="tab-lab">Municipios que se comparan</span>
                <div className="tab-chips">
                  {comparados.map((c, i) => (
                    <span key={c} className="tab-chip">
                      <span className="tab-let" data-letra={LETRAS[i]}>
                        {LETRAS[i]}
                      </span>
                      {nombreDe(c)}
                      <button type="button" aria-label={`Quitar ${nombreDe(c)} de la comparación`} onClick={() => setComparados((x) => x.filter((y) => y !== c))}>
                        ×
                      </button>
                    </span>
                  ))}
                </div>
                <Combo
                  etiqueta="Agregar un municipio"
                  etiquetaOculta
                  municipios={lista}
                  valor={null}
                  excluir={comparados}
                  elegir={(c) => setComparados((x) => (x.length < MAX_COMPARAR ? [...x, c] : x))}
                  placeholder={comparados.length >= MAX_COMPARAR ? `Máximo ${MAX_COMPARAR} municipios` : "Agregar un municipio"}
                  deshabilitado={comparados.length >= MAX_COMPARAR}
                />
                <label className="tab-chk">
                  <input type="checkbox" checked={conEstado} onChange={(e) => setConEstado(e.target.checked)} /> Incluir el estado (Zacatecas)
                </label>
                <p className="tab-ayuda">De 2 a 4 municipios, o un municipio contra el estado.</p>
              </div>
            )}
            {modo === "todos" && (
              <div className="tab-ctl">
                <Combo etiqueta="Municipio a resaltar" municipios={lista} valor={municipio} elegir={setMunicipio} placeholder="Busca un municipio" />
              </div>
            )}
          </div>
          <div className="tab-ficha" aria-live="polite">
            {fichaPortada}
          </div>
        </div>
      </div>

      <div className="tab-cuerpo">
        {panel}
        <div className="tab-contenido">
          <button type="button" className="tab-abrir-panel" aria-expanded={panelAbierto} onClick={() => setPanelAbierto(true)}>
            Indicadores ({nSeleccion})
          </button>
          {modo === "municipio" &&
            (ficha?.estado === "error" ? (
              <p className="aviso aviso-critico">No se pudo leer la ficha de {nombreDe(municipio)}.</p>
            ) : ficha?.estado !== "listo" ? (
              <p className="tab-nota" role="status">
                Leyendo la ficha de {nombreDe(municipio)}…
              </p>
            ) : (
              <ModoMunicipio
                municipio={nombreDe(municipio)}
                ambitos={ambitosA}
                ambito={ambito}
                elegirAmbito={setAmbito}
                cifras={cifras}
                seleccion={seleccionAmbito}
                dibujados={dibujadosAmbito}
                series={series}
                ver={verA}
                puedeVer={puedeVerA}
                textoVer={textoBoton(seleccionAmbito.length, dibujadosAmbito, seleccionAmbito)}
                verLos58={verLos58}
              />
            ))}
          {modo === "comparar" && (
            <ModoComparar
              territorios={territorios}
              conEstado={conEstado}
              ambitos={ambitosMenu}
              seleccion={seleccionComparar}
              dibujados={dibujadosC}
              comparacion={comparacion}
              ver={verC}
              puedeVer={puedeVerC && territorios.length >= 2}
              textoVer={textoBoton(seleccionComparar.length, dibujadosC, seleccionComparar)}
            />
          )}
          {modo === "todos" && <ModoTodos datos={datosB} resaltado={municipio} resaltar={setMunicipio} />}
        </div>
      </div>
    </section>
  )
}
