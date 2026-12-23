/**
 * Las capas electorales del mapa único (decisión del 5 nov, opción B): **Resultados** (UI-06 de E3) y las de
 * la campaña (E4): **Segmentos**, **Prioridad** y **Escenarios**, más **Cobertura** (E11). Comparten la geometría electoral (municipios
 * del estado o secciones de un municipio: un clic baja, como decidió el usuario el 4 nov) y devuelven lo que
 * la vista pinta: zonas y colores del mapa, panel, ventana, leyenda y tabla.
 *
 * El partido por omisión es el que quedó primero en el estado en la elección elegida (nada fijo en el código).
 * Con otra capa (indicadores) las lecturas no se piden.
 */
import { type ReactNode, useMemo, useState } from "react"

import type { crearCliente } from "../api/cliente"
import { guardarEscenario, useEscenarios, usePrioridad, useResultadoEscenario, useSegmentos } from "../campana/datos"
import {
  CLASES_DEMANDA,
  claseDemanda,
  documentosPorMunicipio,
  PERIODO_POR_OMISION,
  type PeriodoDemanda,
  temaPorOmision,
  useDemandaEstatal,
} from "../demanda/datos"
import { DetalleDemanda, ENCABEZADOS_DEMANDA, filasDemanda, PiezasDemanda } from "../demanda/PartesCapa"
import { useCobertura } from "../gira/datos"
import { rutaEntregable } from "../entregables/datos"
import {
  claseCobertura,
  clasePorCortes,
  claseSegmento,
  COBERTURAS,
  coloresCategorias,
  coloresPrioridad,
  cortesQuintiles,
  aNumero,
  formatearIndice,
  RESULTADOS_ESCENARIO,
  SEGMENTOS,
  tramasCategorias,
} from "../campana/formato"
import {
  DetalleCobertura,
  DetalleEscenario,
  DetallePrioridad,
  DetalleSegmento,
  ENCABEZADOS_COBERTURA,
  ENCABEZADOS_ESCENARIO,
  ENCABEZADOS_PRIORIDAD,
  ENCABEZADOS_SEGMENTOS,
  filasCobertura,
  filasEscenario,
  filasPrioridad,
  filasSegmentos,
  FormularioEscenario,
  LEYENDA_ESCENARIO,
  LeyendaCapa,
  muestrasCategorias,
  PiezasCobertura,
  PiezasEscenarios,
  PiezasPrioridad,
  PiezasSegmentos,
  TablaCapa,
  VentanaCapa,
} from "../campana/Partes"
import type { ColeccionMunicipios } from "../territorial/MapaTerritorial"
import { useActores, useDistritos, useElecciones, useFuerza, useGanadores, useMapaElectoral, useResultado } from "./datos"
import { clasificar, type Medida, textoGanador } from "./medidas"
import "./electoral.css"
import { coloresElectorales, etiquetaEleccion, nombreColumna } from "./formato"
import {
  FuerzaTerritorial,
  LeyendaElectoral,
  Matriz,
  PanelElectoral,
  ResumenTerritorio,
  RutaMunicipio,
  Selector,
  TablaZonas,
  VentanaZona,
} from "./Partes"

type Api = ReturnType<typeof crearCliente>
export type CapaElectoral = "resultados" | "demanda" | "segmentos" | "prioridad" | "escenarios" | "cobertura"
export const CAPAS_DE_CAMPANA: readonly CapaElectoral[] = ["segmentos", "prioridad", "escenarios", "cobertura"]
/** Capas por municipio: un clic abre la ventana del municipio, no baja a sus secciones. */
const SOLO_MUNICIPIOS: readonly CapaElectoral[] = ["demanda", "prioridad", "cobertura"]

const ESTADO = "32"
const SIN_CAMPANA = "Esta capa es de la campaña: elige una campaña activa para verla."

interface Entrada {
  api: Api
  /** null = la capa del mapa es otra (indicadores): no se lee nada. */
  capa: CapaElectoral | null
  hayCampana: boolean
  distritos: boolean
  panelAbierto: boolean
  alternarPanel: () => void
  tablaAbierta: boolean
  cerrarTabla: () => void
  verFicha: (cvegeo: string) => void
  /** Encuadra un municipio en el mapa (C-13: los prioritarios de Cobertura). */
  enfocar?: (cvegeo: string) => void
  /** Abre otra pantalla: los accesos directos a la exportación (UI-12). */
  navegar?: (ruta: string) => void
  /** Actor con el que abre la capa «Cobertura» (desde UI-07); null = el candidato de la campaña. */
  actorCobertura?: string | null
  /** Tema con el que abre la capa «Lo que se pide» (desde UI-14); null = el de más documentos. */
  temaDemanda?: string | null
}

export interface SalidaCapa {
  zonas: ColeccionMunicipios | null
  colores: string[]
  tramas: number[]
  contornos: { type: "FeatureCollection"; features: unknown[] } | null
  claveEncuadre: string
  etiqueta: string
  seleccionado: string | null
  seleccionar: (clave: string | null, punto: { x: number; y: number } | null) => void
  limpiar: () => void
  haySeleccion: boolean
  hayTabla: boolean
  izquierda: ReactNode
  ventana: ReactNode
  abajo: ReactNode
  tabla: ReactNode
}

type Propiedades = { cvegeo: string; nombre: string; clase: number | null }

export function useCapaElectoral(e: Entrada): SalidaCapa {
  const { api, capa } = e
  const activa = capa !== null
  const deCampana = capa !== null && CAPAS_DE_CAMPANA.includes(capa)
  // Accesos directos a la exportación (UI-12; diseño del 6 nov): diagnóstico desde Segmentos y Prioridad.
  const irA = e.navegar
  const exportarDiagnostico = irA ? (
    <button type="button" className="elec-volver elec-exportar" onClick={() => irA(rutaEntregable({ tipo: "diagnostico" }))}>
      Exportar diagnóstico
    </button>
  ) : null

  const lecturaElecciones = useElecciones(api, activa)
  const elecciones = useMemo(() => (lecturaElecciones?.estado === "listo" ? lecturaElecciones.datos : []), [lecturaElecciones])

  // --- escenarios (se declaran antes: el escenario elegido decide la elección de la geometría)
  const [vuelta, setVuelta] = useState(0)
  const lecturaEscenarios = useEscenarios(api, capa === "escenarios" && e.hayCampana, vuelta)
  const escenarios = lecturaEscenarios?.estado === "listo" ? lecturaEscenarios.datos : []
  const [escenarioId, setEscenarioId] = useState<number | null>(null)
  const escenario = escenarios.find((x) => x.id === escenarioId) ?? null
  const [formulario, setFormulario] = useState(false)

  const [eleccionElegida, setEleccionElegida] = useState<number | null>(null)
  const idEleccion = capa === "escenarios" && escenario ? escenario.eleccion_id : eleccionElegida
  const eleccion = elecciones.find((x) => x.id === idEleccion) ?? elecciones.at(-1) ?? null

  const [municipio, setMunicipio] = useState<{ clave: string; nombre: string } | null>(null)
  const [seccion, setSeccion] = useState<{ clave: string; punto: { x: number; y: number } | null } | null>(null)
  // Prioridad y Cobertura son por municipio: no bajan a secciones.
  const enMunicipio = capa !== null && SOLO_MUNICIPIOS.includes(capa) ? null : municipio

  const delEstado = useResultado(api, "estado", activa ? ESTADO : null)
  const [partidoElegido, setPartidoElegido] = useState<string | null>(null)
  const primeroEstatal =
    delEstado?.estado === "listo" ? (delEstado.datos.elecciones.find((x) => x.eleccion.id === eleccion?.id)?.resumen?.primero ?? null) : null
  const opciones = eleccion ? [...eleccion.partidos.map((p) => p.clave), ...eleccion.independientes] : []
  const partido = partidoElegido && opciones.includes(partidoElegido) ? partidoElegido : (primeroEstatal ?? opciones[0] ?? null)

  const lecturaMapa = useMapaElectoral(api, activa ? (eleccion?.id ?? null) : null, partido, enMunicipio?.clave ?? null)
  const mapa = lecturaMapa?.estado === "listo" ? lecturaMapa.datos : null
  // C-23: qué se ve en Resultados; la planilla ganadora se pide solo cuando se ve o hay una zona abierta.
  const [medida, setMedida] = useState<Medida>("partido")
  const lecturaGanadores = useGanadores(
    api,
    capa === "resultados" && eleccion && (medida === "ganador" || seccion !== null) ? eleccion.id : null,
    enMunicipio?.clave ?? null,
  )
  const ganadores = lecturaGanadores?.estado === "listo" ? lecturaGanadores.datos : null
  const clasificacion = useMemo(
    () => (capa === "resultados" && mapa && medida !== "partido" ? clasificar(medida, mapa, ganadores) : null),
    [capa, mapa, medida, ganadores],
  )
  const contornos = useDistritos(api, activa && e.distritos)

  const territorio = seccion && capa === "resultados"
    ? { nivel: "seccion", clave: seccion.clave }
    : enMunicipio
      ? { nivel: "municipio", clave: enMunicipio.clave }
      : { nivel: "estado", clave: ESTADO }
  const resultado = useResultado(api, territorio.nivel, capa === "resultados" ? territorio.clave : null)

  const [modo, setModo] = useState<"partido" | "actor">("partido")
  const actores = useActores(api, capa === "resultados")
  const [actor, setActor] = useState<string | null>(null)
  const fuerza = useFuerza(
    api,
    capa !== "resultados" ? null : modo === "partido" ? (partido ? { partido } : null) : actor ? { actor } : null,
  )

  // --- capas de la campaña
  const segmentos = useSegmentos(api, capa === "segmentos" && e.hayCampana, enMunicipio?.clave ?? null)
  const segmentoMunicipio = useSegmentos(api, capa === "segmentos" && e.hayCampana && enMunicipio !== null, null)
  const prioridad = usePrioridad(api, capa === "prioridad" && e.hayCampana)
  const [actorCobertura, setActorCobertura] = useState<string | null>(e.actorCobertura ?? null)
  const cobertura = useCobertura(api, capa === "cobertura" && e.hayCampana, actorCobertura)
  // «Lo que se pide» es pública: no depende de la campaña.
  const [mesesDemanda, setMesesDemanda] = useState<PeriodoDemanda>(PERIODO_POR_OMISION)
  const [temaElegido, setTemaElegido] = useState<string | null>(e.temaDemanda ?? null)
  const demanda = useDemandaEstatal(api, capa === "demanda", mesesDemanda)
  const nivelEscenario = enMunicipio ? "seccion" : "municipio"
  const resultadoEscenario = useResultadoEscenario(api, capa === "escenarios" ? escenarioId : null, nivelEscenario)

  const datosSegmentos = segmentos?.estado === "listo" ? segmentos.datos : null
  const datosPrioridad = prioridad?.estado === "listo" ? prioridad.datos : null
  const datosEscenario = resultadoEscenario?.estado === "listo" ? resultadoEscenario.datos : null
  const datosCobertura = cobertura?.estado === "listo" ? cobertura.datos : null
  const datosDemanda = demanda?.estado === "listo" ? demanda.datos : null
  const temaDemanda =
    datosDemanda && temaElegido && datosDemanda.por_tema.some((g) => g.clave === temaElegido)
      ? temaElegido
      : datosDemanda
        ? temaPorOmision(datosDemanda)
        : null
  const cuentasDemanda = useMemo(
    () => (datosDemanda ? documentosPorMunicipio(datosDemanda, temaDemanda) : new Map<string, { documentos: number }>()),
    [datosDemanda, temaDemanda],
  )

  // --- colores del mapa
  const cortesPrioridad = useMemo(
    () => cortesQuintiles((datosPrioridad?.filas ?? []).flatMap((f) => (aNumero(f.indice) === null ? [] : [aNumero(f.indice) as number]))),
    [datosPrioridad],
  )
  const { colores, tramas, clases } = useMemo(() => {
    if (capa === "segmentos") {
      const por = new Map((datosSegmentos?.filas ?? []).map((f) => [f.clave, claseSegmento(f.segmento)]))
      return { colores: coloresCategorias(SEGMENTOS), tramas: tramasCategorias(SEGMENTOS), clases: por }
    }
    if (capa === "prioridad") {
      const por = new Map((datosPrioridad?.filas ?? []).map((f) => [f.cvegeo, clasePorCortes(aNumero(f.indice), cortesPrioridad.cortes)]))
      return { colores: coloresPrioridad(cortesPrioridad.cortes.length), tramas: [], clases: por }
    }
    if (capa === "escenarios") {
      const por = new Map((datosEscenario?.filas ?? []).map((f) => [f.clave, f.gana ? 0 : 1]))
      return { colores: coloresCategorias(RESULTADOS_ESCENARIO), tramas: [], clases: por }
    }
    if (capa === "cobertura") {
      const por = new Map((datosCobertura?.filas ?? []).map((f) => [f.cvegeo, claseCobertura(f.clasificacion)]))
      return { colores: coloresCategorias(COBERTURAS), tramas: [], clases: por }
    }
    if (capa === "demanda") {
      // Un municipio sin señales del tema tiene 0 documentos (clase 0), no «sin dato».
      const por = new Map(
        datosDemanda ? (mapa?.features ?? []).map((f) => [f.properties.clave, claseDemanda(cuentasDemanda.get(f.properties.clave)?.documentos ?? 0)]) : [],
      )
      return { colores: CLASES_DEMANDA.map((c) => c.color), tramas: [], clases: por }
    }
    if (clasificacion) return { colores: clasificacion.colores, tramas: [], clases: clasificacion.clases }
    return { colores: coloresElectorales(mapa?.metadatos.leyenda.cortes.length ?? 0), tramas: [], clases: null }
  }, [capa, datosSegmentos, datosPrioridad, datosEscenario, datosCobertura, datosDemanda, cuentasDemanda, cortesPrioridad, mapa, clasificacion])

  const zonas = useMemo<ColeccionMunicipios | null>(() => {
    if (!mapa || !activa) return null
    return {
      type: "FeatureCollection",
      features: mapa.features.map((f) => ({
        ...f,
        properties: {
          ...f.properties,
          cvegeo: f.properties.clave,
          clase: clases ? (clases.get(f.properties.clave) ?? null) : f.properties.clase,
        } as Propiedades,
      })),
    } as ColeccionMunicipios
  }, [mapa, activa, clases])

  // --- selección
  const seleccionar = (clave: string | null, punto: { x: number; y: number } | null) => {
    if (clave === null) return setSeccion(null)
    if (mapa?.metadatos.nivel === "municipio" && !(capa !== null && SOLO_MUNICIPIOS.includes(capa))) {
      const nombre = mapa.features.find((f) => f.properties.clave === clave)?.properties.nombre ?? clave
      setMunicipio({ clave, nombre })
      setSeccion(null)
    } else {
      setSeccion({ clave, punto })
    }
  }
  const volverAlEstado = () => {
    setMunicipio(null)
    setSeccion(null)
  }
  const zonaElegida = seccion ? (mapa?.features.find((f) => f.properties.clave === seccion.clave)?.properties ?? null) : null
  const nombreZona = zonaElegida?.nombre ?? seccion?.clave ?? ""
  const verFichaMunicipio = enMunicipio ? () => e.verFicha(enMunicipio.clave) : undefined
  const ruta = enMunicipio ? <RutaMunicipio municipio={enMunicipio} volver={volverAlEstado} verFicha={verFichaMunicipio} /> : null

  // --- lo que se pinta, por capa
  const avisoCampana = deCampana && !e.hayCampana ? <p className="aviso superficie">{SIN_CAMPANA}</p> : null
  const errorLectura = (lectura: { estado: string } | null, que: string) =>
    lectura?.estado === "error" ? <p className="aviso aviso-critico">No se pudo leer {que}.</p> : null
  const cargando = (lectura: { estado: string } | null) =>
    lectura?.estado === "cargando" ? (
      <p className="texto-2" role="status">
        Cargando…
      </p>
    ) : null
  const nivelTexto = enMunicipio ? "secciones" : "municipios"
  const fuenteCampana = `Cálculo de VETA sobre los cómputos del ${eleccion?.fuente ?? "IEEZ"} · configuración vigente de la campaña`

  let izquierda: ReactNode = null
  let ventana: ReactNode = null
  let abajo: ReactNode = null
  let tabla: ReactNode = null
  let hayTabla = false

  if (capa === "resultados") {
    const selector = elecciones.length > 0 ? (
      <Selector
        elecciones={elecciones}
        eleccion={eleccion}
        elegirEleccion={(id) => {
          setEleccionElegida(id)
          setSeccion(null)
        }}
        partido={partido}
        elegirPartido={setPartidoElegido}
        municipio={enMunicipio}
        volver={volverAlEstado}
        verFicha={verFichaMunicipio}
        medida={medida}
        elegirMedida={setMedida}
      />
    ) : null
    const nombrePartido = partido && eleccion ? nombreColumna(partido, eleccion) : null
    const titulo = resultado?.estado === "listo" ? resultado.datos.nombre : territorio.nivel === "estado" ? "Zacatecas" : "Cargando…"
    izquierda = (
      <>
        {lecturaElecciones?.estado === "error" && <p className="aviso aviso-critico superficie">No se pudieron leer las elecciones.</p>}
        {lecturaElecciones?.estado === "listo" && elecciones.length === 0 && (
          <p className="aviso superficie">Todavía no hay cómputos cargados. Súbelos desde el centro de datos.</p>
        )}
        <PanelElectoral titulo={titulo} abierto={e.panelAbierto} alternar={e.alternarPanel}>
          {selector}
          {resultado?.estado === "error" && <p className="texto-2">Sin resultados para este territorio.</p>}
          {resultado?.estado === "cargando" && (
            <p className="texto-2" role="status">
              Cargando resultados…
            </p>
          )}
          {resultado?.estado === "listo" && (
            <>
              <ResumenTerritorio resultado={resultado.datos} eleccion={eleccion} />
              <Matriz resultado={resultado.datos} eleccion={eleccion} />
            </>
          )}
          <FuerzaTerritorial
            fuerza={fuerza?.estado === "listo" ? fuerza.datos : null}
            cargando={fuerza?.estado === "cargando"}
            modo={modo}
            cambiarModo={setModo}
            actores={actores}
            actor={actor}
            elegirActor={(clave) => setActor(clave || null)}
            partidoNombre={nombrePartido}
            eleccion={eleccion}
          />
        </PanelElectoral>
      </>
    )
    if (seccion && zonaElegida && mapa) {
      const planilla = textoGanador(ganadores?.filas.find((g) => g.clave === zonaElegida.clave), eleccion)
      ventana = <VentanaZona zona={zonaElegida} mapa={mapa} punto={seccion.punto} cerrar={() => setSeccion(null)} planilla={planilla} />
    }
    abajo = !mapa ? null : clasificacion ? (
      <LeyendaCapa
        titulo={clasificacion.titulo}
        subtitulo={clasificacion.subtitulo}
        muestras={clasificacion.muestras}
        sinDato="Sin dato"
        nota={clasificacion.nota}
        fuente={`Fuente: ${mapa.metadatos.eleccion.fuente} · cómputo de ${etiquetaEleccion(mapa.metadatos.eleccion)}`}
      />
    ) : (
      <LeyendaElectoral mapa={mapa} colores={colores} />
    )
    hayTabla = mapa !== null
    tabla = mapa ? <TablaZonas mapa={mapa} abierta={e.tablaAbierta} cerrar={e.cerrarTabla} /> : null
  }

  if (capa === "segmentos") {
    const filaMunicipio =
      enMunicipio && segmentoMunicipio?.estado === "listo"
        ? (segmentoMunicipio.datos.filas.find((f) => f.clave === enMunicipio.clave) ?? null)
        : null
    izquierda = (
      <>
        {avisoCampana}
        <PanelElectoral titulo="Segmentos" subtitulo="Dónde gana, disputa, puede recuperar o perdió la campaña" abierto={e.panelAbierto} alternar={e.alternarPanel}>
          {ruta && <div className="elec-selector elec-selector-incrustado">{ruta}</div>}
          {errorLectura(segmentos, "los segmentos")}
          {cargando(segmentos)}
          {datosSegmentos && <PiezasSegmentos datos={datosSegmentos} territorio={filaMunicipio} eleccion={eleccion} />}
          {datosSegmentos && exportarDiagnostico}
        </PanelElectoral>
      </>
    )
    const fila = seccion ? datosSegmentos?.filas.find((f) => f.clave === seccion.clave) : null
    if (seccion) {
      ventana = (
        <VentanaCapa ceja="SEGMENTO DE LA CAMPAÑA" titulo={nombreZona} punto={seccion.punto} cerrar={() => setSeccion(null)} fuente={fuenteCampana}>
          {fila ? <DetalleSegmento fila={fila} eleccion={eleccion} /> : <p className="texto-2">Sin segmento calculado.</p>}
        </VentanaCapa>
      )
    }
    abajo = datosSegmentos ? (
      <LeyendaCapa
        titulo="Segmento de la campaña"
        subtitulo={`Por ${enMunicipio ? "sección" : "municipio"}; margen de disputa de la configuración vigente`}
        muestras={muestrasCategorias(SEGMENTOS)}
        sinDato="Sin segmento calculado"
        nota={datosSegmentos.filas.some((f) => f.estimado) ? "Hay valores estimados: 2021 por sección se liga por número de sección." : null}
        fuente={fuenteCampana}
      />
    ) : null
    hayTabla = datosSegmentos !== null
    tabla = datosSegmentos ? (
      <TablaCapa
        abierta={e.tablaAbierta}
        cerrar={e.cerrarTabla}
        titulo={`Segmentos por ${enMunicipio ? `sección de ${enMunicipio.nombre}` : "municipio"} · ${datosSegmentos.leyenda}`}
        encabezados={ENCABEZADOS_SEGMENTOS}
        filas={filasSegmentos(datosSegmentos.filas, eleccion)}
      />
    ) : null
  }

  if (capa === "prioridad") {
    izquierda = (
      <>
        {avisoCampana}
        <PanelElectoral titulo="Prioridad" subtitulo="Índice de 0 a 100 con sus cuatro componentes" abierto={e.panelAbierto} alternar={e.alternarPanel}>
          {errorLectura(prioridad, "la prioridad")}
          {cargando(prioridad)}
          {datosPrioridad && <PiezasPrioridad datos={datosPrioridad} />}
          {datosPrioridad && exportarDiagnostico}
        </PanelElectoral>
      </>
    )
    const fila = seccion ? datosPrioridad?.filas.find((f) => f.cvegeo === seccion.clave) : null
    if (seccion) {
      ventana = (
        <VentanaCapa
          ceja="ÍNDICE DE PRIORIDAD"
          titulo={nombreZona}
          punto={seccion.punto}
          cerrar={() => setSeccion(null)}
          verFicha={() => e.verFicha(seccion.clave)}
          fuente={fuenteCampana}
        >
          {fila && datosPrioridad ? <DetallePrioridad fila={fila} pesos={datosPrioridad.pesos} /> : <p className="texto-2">Sin prioridad calculada.</p>}
        </VentanaCapa>
      )
    }
    const { minimo, cortes } = cortesPrioridad
    abajo = datosPrioridad ? (
      <LeyendaCapa
        titulo="Índice de prioridad"
        subtitulo="Quintiles: cada color reúne a una quinta parte de los municipios con índice"
        muestras={cortes.map((c, i) => ({
          color: colores[i] ?? "",
          texto: i === 0 ? `${formatearIndice(String(minimo))} a ${formatearIndice(String(c))}` : `más de ${formatearIndice(String(cortes[i - 1]))} a ${formatearIndice(String(c))}`,
        }))}
        sinDato={datosPrioridad.filas.some((f) => f.indice === null) ? "Sin índice (falta un componente)" : null}
        nota="Más alto, más prioridad. Describe patrones del municipio en conjunto, no de las personas."
        fuente={fuenteCampana}
      />
    ) : null
    hayTabla = datosPrioridad !== null
    tabla = datosPrioridad ? (
      <TablaCapa
        abierta={e.tablaAbierta}
        cerrar={e.cerrarTabla}
        titulo={`Prioridad por municipio · ${datosPrioridad.leyenda}`}
        encabezados={ENCABEZADOS_PRIORIDAD}
        filas={filasPrioridad(datosPrioridad.filas)}
      />
    ) : null
  }

  if (capa === "escenarios") {
    const formularioEscenario = formulario ? (
      <FormularioEscenario
        elecciones={elecciones}
        eleccionInicial={eleccion}
        cancelar={() => setFormulario(false)}
        guardar={async (nuevo) => {
          const r = await guardarEscenario(api, nuevo)
          if ("error" in r) return r.error
          setFormulario(false)
          setEscenarioId(r.escenario.id)
          setVuelta((v) => v + 1)
          return null
        }}
      />
    ) : null
    izquierda = (
      <>
        {avisoCampana}
        <PanelElectoral titulo="Escenarios de alianza" subtitulo="Qué pasaría si se suman partidos" abierto={e.panelAbierto} alternar={e.alternarPanel}>
          {ruta && <div className="elec-selector elec-selector-incrustado">{ruta}</div>}
          {errorLectura(lecturaEscenarios, "los escenarios")}
          {errorLectura(resultadoEscenario, "el resultado del escenario")}
          {e.hayCampana && (
            <PiezasEscenarios
              escenarios={escenarios}
              elegido={escenario}
              elegir={(id) => {
                setEscenarioId(id)
                setSeccion(null)
              }}
              resultado={datosEscenario}
              cargando={resultadoEscenario?.estado === "cargando"}
              elecciones={elecciones}
              formulario={formularioEscenario}
              abrirFormulario={() => setFormulario(true)}
              nivel={nivelTexto}
            />
          )}
          {e.hayCampana && irA && escenario && (
            <button
              type="button"
              className="elec-volver elec-exportar"
              onClick={() => irA(rutaEntregable({ tipo: "escenarios", escenario: escenario.id }))}
            >
              Exportar escenario
            </button>
          )}
        </PanelElectoral>
      </>
    )
    const fila = seccion ? datosEscenario?.filas.find((f) => f.clave === seccion.clave) : null
    if (seccion) {
      ventana = (
        <VentanaCapa ceja={LEYENDA_ESCENARIO.toUpperCase()} titulo={nombreZona} punto={seccion.punto} cerrar={() => setSeccion(null)} fuente={fuenteCampana}>
          {fila ? <DetalleEscenario fila={fila} eleccion={eleccion} /> : <p className="texto-2">Sin resultado del escenario.</p>}
        </VentanaCapa>
      )
    }
    abajo =
      escenario && datosEscenario ? (
        <LeyendaCapa
          titulo={escenario.nombre}
          subtitulo={`${LEYENDA_ESCENARIO} Base: ${eleccion ? etiquetaEleccion(eleccion) : ""}`}
          muestras={muestrasCategorias(RESULTADOS_ESCENARIO)}
          sinDato="Sin resultado"
          nota={datosEscenario.filas.some((f) => f.estimado) ? "Hay valores estimados: 2021 por sección se liga por número de sección." : null}
          fuente={fuenteCampana}
        />
      ) : null
    hayTabla = datosEscenario !== null
    tabla = datosEscenario ? (
      <TablaCapa
        abierta={e.tablaAbierta}
        cerrar={e.cerrarTabla}
        titulo={`${escenario?.nombre ?? "Escenario"} por ${enMunicipio ? "sección" : "municipio"} · ${LEYENDA_ESCENARIO}`}
        encabezados={ENCABEZADOS_ESCENARIO}
        filas={filasEscenario(datosEscenario.filas, eleccion)}
      />
    ) : null
  }

  if (capa === "cobertura") {
    const actorNombre = datosCobertura?.actor.nombre ?? ""
    const fuenteCobertura = "Cálculo de VETA sobre notas y videos públicos · configuración vigente de la campaña"
    izquierda = (
      <>
        {avisoCampana}
        <PanelElectoral titulo="Cobertura" subtitulo="Dónde ha estado y de dónde ha hablado el actor" abierto={e.panelAbierto} alternar={e.alternarPanel}>
          {errorLectura(cobertura, "la cobertura")}
          {cargando(cobertura)}
          {datosCobertura && (
            <PiezasCobertura
              datos={datosCobertura}
              elegirActor={setActorCobertura}
              abrirGira={irA ? () => irA("/gira") : undefined}
              elegirMunicipio={(cvegeo) => {
                e.enfocar?.(cvegeo)
                seleccionar(cvegeo, null)
              }}
            />
          )}
        </PanelElectoral>
      </>
    )
    const fila = seccion ? datosCobertura?.filas.find((f) => f.cvegeo === seccion.clave) : null
    if (seccion) {
      ventana = (
        <VentanaCapa
          ceja="COBERTURA"
          titulo={nombreZona}
          punto={seccion.punto}
          cerrar={() => setSeccion(null)}
          verFicha={() => e.verFicha(seccion.clave)}
          fuente={fuenteCobertura}
        >
          {fila ? <DetalleCobertura fila={fila} actor={actorNombre} /> : <p className="texto-2">Sin cobertura calculada.</p>}
        </VentanaCapa>
      )
    }
    abajo = datosCobertura ? (
      <LeyendaCapa
        titulo={`Cobertura de ${actorNombre}`}
        subtitulo={datosCobertura.base ? `Del ${datosCobertura.base.periodo_inicio} al ${datosCobertura.base.periodo_fin}` : undefined}
        muestras={muestrasCategorias(COBERTURAS)}
        sinDato="Sin clase calculada"
        nota="Solo lo que publica la prensa: no es la agenda de nadie."
        fuente={fuenteCobertura}
      />
    ) : null
    hayTabla = datosCobertura !== null
    tabla = datosCobertura ? (
      <TablaCapa
        abierta={e.tablaAbierta}
        cerrar={e.cerrarTabla}
        titulo={`Cobertura de ${actorNombre} por municipio, por índice de prioridad`}
        encabezados={ENCABEZADOS_COBERTURA}
        filas={filasCobertura(datosCobertura.filas)}
      />
    ) : null
  }

  if (capa === "demanda") {
    const nombreTema = datosDemanda?.por_tema.find((g) => g.clave === temaDemanda)?.nombre ?? "Sin tema"
    const fuenteDemanda = "Cálculo de VETA sobre notas públicas con señales de demanda · conteo de documentos"
    izquierda = (
      <PanelElectoral titulo="Lo que se pide" subtitulo="Documentos con quejas, peticiones o problemas por municipio" abierto={e.panelAbierto} alternar={e.alternarPanel}>
        {errorLectura(demanda, "la demanda")}
        {cargando(demanda)}
        {datosDemanda && (
          <PiezasDemanda
            datos={datosDemanda}
            tema={temaDemanda}
            elegirTema={setTemaElegido}
            meses={mesesDemanda}
            elegirMeses={setMesesDemanda}
            abrirPantalla={irA ? () => irA("/demanda") : undefined}
          />
        )}
      </PanelElectoral>
    )
    if (seccion) {
      ventana = (
        <VentanaCapa
          ceja="LO QUE SE PIDE"
          titulo={nombreZona}
          punto={seccion.punto}
          cerrar={() => setSeccion(null)}
          verFicha={() => e.verFicha(seccion.clave)}
          fuente={fuenteDemanda}
        >
          <DetalleDemanda temaNombre={nombreTema} cuenta={cuentasDemanda.get(seccion.clave) ?? null} />
        </VentanaCapa>
      )
    }
    abajo = datosDemanda ? (
      <LeyendaCapa
        titulo={`Lo que se pide: ${nombreTema}`}
        subtitulo={datosDemanda.desde ? `Notas publicadas del ${datosDemanda.desde} al ${datosDemanda.hasta}` : `Todo el historial, hasta el ${datosDemanda.hasta}`}
        muestras={CLASES_DEMANDA.map((c) => ({ color: c.color, texto: c.texto }))}
        nota="Señal de quien publica, no encuesta: cuenta documentos, no personas, de todos los medios."
        fuente={fuenteDemanda}
      />
    ) : null
    const municipiosMapa = (mapa?.features ?? []).map((f) => ({ clave: f.properties.clave, nombre: f.properties.nombre }))
    hayTabla = datosDemanda !== null && municipiosMapa.length > 0
    tabla = hayTabla ? (
      <TablaCapa
        abierta={e.tablaAbierta}
        cerrar={e.cerrarTabla}
        titulo={`Documentos de ${nombreTema} por municipio`}
        encabezados={ENCABEZADOS_DEMANDA}
        filas={filasDemanda(municipiosMapa, cuentasDemanda)}
      />
    ) : null
  }

  return {
    zonas,
    colores,
    tramas,
    contornos: contornos as unknown as SalidaCapa["contornos"],
    claveEncuadre: enMunicipio?.clave ?? ESTADO,
    etiqueta: enMunicipio ? `Mapa de las secciones de ${enMunicipio.nombre}` : "Mapa de los municipios",
    seleccionado: seccion?.clave ?? null,
    seleccionar,
    limpiar: () => setSeccion(null),
    haySeleccion: seccion !== null,
    hayTabla,
    izquierda,
    ventana,
    abajo: (
      <>
        {abajo}
        {lecturaMapa?.estado === "error" && (
          <p className="aviso aviso-critico superficie" role="alert">
            No se pudo leer el mapa electoral.
          </p>
        )}
      </>
    ),
    tabla,
  }
}
