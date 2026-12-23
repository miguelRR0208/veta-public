/**
 * UI-08 «Entorno político» (E8, sesión 7; E9, sesión 5; rediseños del 16 nov y del 9 dic 2026, maqueta
 * `Diseño/Maquetas/maqueta-entorno/entorno-v1.html`). Arriba, la portada (cifras del periodo y «Lo que se movió»)
 * y las tarjetas de los contendientes, que sirven para elegir al actor. Dos vistas:
 * - «Por actor»: «Lo que se dice» (las dos voces: otros actores y percepción; y lo que dice él, filtrable por tema
 *   y tipo), «Propuestas» (escalera de concreción con su fuente y lado a lado), «Ficha del rival» (solo rivales),
 *   «Trayectoria» y «Verificador de cifras».
 * - «Toda la conversación»: «Percepción», «Alertas», «Temas», «Narrativas» y «Volumen».
 * El estado (vista, actor, pestaña, periodo y municipio) vive en la dirección: se puede recargar y compartir.
 * Todo es señal de quien publica y para revisión humana (R7, R10, RF-M3-14).
 */
import { Tabs } from "radix-ui"
import { type ReactNode, useEffect, useMemo, useState } from "react"

import type { crearCliente } from "../api/cliente"
import { useOpciones } from "../encuestas/datos"
import { CabeceraActor } from "./Cabecera"
import { useConsistencia, useTrayectoria } from "./datos"
import { Flancos } from "./Flancos"
import {
  type ConsultaPeriodo,
  consultaPeriodo,
  iso,
  type EleccionPeriodo,
  useActividad,
  useAlertas,
  useCatalogo,
  useLectura,
  useMenciones,
  useNarrativas,
  usePercepcion,
  usePropuestas,
  useRival,
  useTemas,
} from "./conversacion"
import { AlertasSemana, MatrizTemas, TablaNarrativas } from "./General"
import { ModoLectura } from "./ModoLectura"
import { FichaDelRival, LadoALado, LoQueSeDice, PropuestasDe } from "./PorActor"
import { PestanaPercepcion } from "./Percepcion"
import { Portada, propuestasDe, Tarjetas } from "./Portada"
import { useVolumen } from "./notas"
import { SelectorMunicipio, SelectorPeriodo } from "./PiezasConversacion"
import { useRevision } from "./Revision"
import { Trayectoria, Verificador } from "./TrayectoriaCifras"
import { PestanaVolumen } from "./Volumen"
import "../discurso/discurso.css"
import "./entorno.css"
import "./ento.css"
import "../territorial/territorial.css"
import "../encuestas/encuestas.css"

type Api = ReturnType<typeof crearCliente>
type Vista = "actor" | "conversacion"
type Pestana = "dice" | "flancos" | "propuestas" | "rival" | "trayectoria" | "verificador"
type Seccion = "percepcion" | "alertas" | "temas" | "narrativas" | "volumen"
const PESTANAS: readonly Pestana[] = ["dice", "flancos", "propuestas", "rival", "trayectoria", "verificador"]
const SECCIONES: readonly Seccion[] = ["percepcion", "alertas", "temas", "narrativas", "volumen"]
const TIPOS_PERIODO = ["ventana", "dias30", "todo", "personalizado"] as const
const FECHA = /^\d{4}-\d{2}-\d{2}$/
const CVEGEO = /^\d{5}$/
const CLAVE = /^[a-z][a-z0-9_]{0,59}$/

export interface Inicio {
  /** Modo lectura (para el candidato, en el teléfono) en lugar de la pantalla completa del operador. */
  lectura: boolean
  vista: Vista
  pestana: Pestana
  seccion: Seccion
  actor: string | null
  periodo: EleccionPeriodo
  municipio: string | null
}

/** Estado inicial desde la dirección (accesos directos de Panorama y enlaces compartidos). */
export function leerInicio(busqueda: string): Inicio {
  const q = new URLSearchParams(busqueda)
  const tipo = TIPOS_PERIODO.find((x) => x === q.get("periodo")) ?? "ventana"
  const desde = q.get("desde") ?? ""
  const hasta = q.get("hasta") ?? ""
  const periodo: EleccionPeriodo =
    tipo === "personalizado" ? { tipo, desde: FECHA.test(desde) ? desde : "", hasta: FECHA.test(hasta) ? hasta : "" } : { tipo }
  const actor = q.get("actor")
  const municipio = q.get("municipio")
  return {
    lectura: q.get("modo") === "lectura",
    vista: q.get("vista") === "conversacion" ? "conversacion" : "actor",
    pestana: PESTANAS.find((x) => x === q.get("pestana")) ?? "dice",
    seccion: SECCIONES.find((x) => x === q.get("seccion")) ?? "percepcion",
    actor: actor && CLAVE.test(actor) ? actor : null,
    periodo,
    municipio: municipio && CVEGEO.test(municipio) ? municipio : null,
  }
}

/** La parte `?…` de la dirección que corresponde al estado (sin los valores por omisión). */
export function escribirInicio(e: Inicio): string {
  const q = new URLSearchParams()
  if (e.lectura) q.set("modo", "lectura")
  if (e.vista === "conversacion") {
    q.set("vista", "conversacion")
    q.set("seccion", e.seccion)
  } else {
    if (e.actor) q.set("actor", e.actor)
    if (e.pestana !== "dice") q.set("pestana", e.pestana)
  }
  if (e.periodo.tipo !== "ventana") q.set("periodo", e.periodo.tipo)
  if (e.periodo.tipo === "personalizado") {
    if (e.periodo.desde) q.set("desde", e.periodo.desde)
    if (e.periodo.hasta) q.set("hasta", e.periodo.hasta)
  }
  if (e.municipio) q.set("municipio", e.municipio)
  const texto = q.toString()
  return texto ? `?${texto}` : ""
}

type Leida<T> = { estado: "cargando" } | { estado: "error" } | { estado: "listo"; datos: T } | null
const listo = <T,>(l: Leida<T>): T | null => (l?.estado === "listo" ? l.datos : null)

export function Entorno({
  api,
  campanaId,
  candidato,
  navegar,
}: {
  api: Api
  campanaId: number | null
  candidato: string | null
  navegar?: (ruta: string) => void
}) {
  const inicio = useMemo(() => leerInicio(window.location.search), [])
  const opciones = useOpciones(api)
  const catalogo = listo(useCatalogo(api))
  const contendientes = opciones.estado === "listo" ? opciones.datos.actores.filter((a) => a.grupo === "contendiente") : []
  const nombre = (clave: string) =>
    contendientes.find((a) => a.clave === clave)?.nombre ?? catalogo?.actores.find((a) => a.clave === clave)?.nombre ?? clave
  const [elegido, setElegido] = useState<string | null>(inicio.actor)
  const omision = contendientes.find((a) => a.clave === candidato)?.clave ?? contendientes[0]?.clave ?? null
  const actor = elegido ?? omision
  const esRival = actor !== null && actor !== candidato
  const [lectura, setLectura] = useState(inicio.lectura)
  const [vista, setVista] = useState<Vista>(inicio.vista)
  const [pestanaElegida, setPestana] = useState<Pestana>(inicio.pestana)
  const pestana = pestanaElegida === "rival" && !esRival ? "dice" : pestanaElegida
  const [seccion, setSeccion] = useState<Seccion>(inicio.seccion)
  const [eleccion, setEleccion] = useState<EleccionPeriodo>(inicio.periodo)
  const [municipio, setMunicipio] = useState<string | null>(inicio.municipio)
  const [sobre, setSobre] = useState<string | null>(null)
  // Mientras se escribe un periodo personalizado incompleto se sigue viendo el último periodo válido.
  const [valido, setValido] = useState<ConsultaPeriodo>(() => consultaPeriodo(inicio.periodo, new Date()) ?? {})
  const per = useMemo(() => consultaPeriodo(eleccion, new Date()), [eleccion])
  const periodo = per ?? valido
  const cambiarPeriodo = (e: EleccionPeriodo) => {
    setEleccion(e)
    const nuevo = consultaPeriodo(e, new Date())
    if (nuevo !== null) setValido(nuevo)
  }
  // En modo lectura no se piden las lecturas de la pantalla completa: todo llega en una sola.
  const porActor = !lectura && vista === "actor"
  const general = !lectura && vista === "conversacion"

  useEffect(() => {
    const direccion = `${window.location.pathname}${escribirInicio({ lectura, vista, pestana, seccion, actor: elegido, periodo: eleccion, municipio })}`
    if (direccion !== `${window.location.pathname}${window.location.search}`) window.history.replaceState(window.history.state, "", direccion)
  }, [lectura, vista, pestana, seccion, elegido, eleccion, municipio])

  const revision = useRevision(api, lectura ? null : campanaId)
  // Portada, tarjetas, cabecera, lado a lado y ficha del rival comparten la matriz de temas y el resumen de
  // percepción, los dos de todo el estado (el municipio solo filtra donde se dice).
  const temas = useTemas(api, !lectura, periodo)
  const percepcionGeneral = usePercepcion(api, !lectura, null, periodo, null, 0)
  const alertas = useAlertas(api, !lectura, true)
  const resumenLectura = useLectura(api, lectura, periodo)
  const enDice = porActor && pestana === "dice"
  const enFlancos = porActor && pestana === "flancos"
  // Las 300 citas solo hacen falta para leer «Lo que se dice»; la cabecera y la ficha del rival usan 20.
  const menciones = useMenciones(api, porActor ? actor : null, periodo, enDice ? municipio : null, enDice ? undefined : 20)
  const percepcionActor = usePercepcion(api, (enDice || enFlancos) && actor !== null, actor, periodo, enDice ? municipio : null)
  const enPercepcion = general && seccion === "percepcion"
  const percepcionMunicipio = usePercepcion(api, enPercepcion && municipio !== null, null, periodo, municipio, 0)
  const percepcionSobre = usePercepcion(api, enPercepcion && sobre !== null, sobre, periodo, municipio)
  const propuestas = usePropuestas(api, porActor && pestana === "propuestas" ? actor : null)
  const enFicha = porActor && pestana === "rival" ? actor : null
  const rival = useRival(api, enFicha, periodo)
  const actividad = useActividad(api, enFicha, periodo)
  const trayectoria = useTrayectoria(api, porActor && pestana === "trayectoria" ? actor : null)
  const consistencia = useConsistencia(api, porActor && (pestana === "verificador" || enFlancos) ? actor : null)
  const narrativas = useNarrativas(api, general && seccion === "narrativas", periodo, municipio)
  const volumen = useVolumen(api, general && seccion === "volumen")
  const conMunicipio = enDice || (general && (seccion === "narrativas" || seccion === "percepcion"))
  const sinPeriodo = porActor ? ["propuestas", "trayectoria", "verificador"].includes(pestana) : seccion === "alertas" || seccion === "volumen"

  function mostrar<T>(lectura: Leida<T>, que: string, ver: (datos: T) => ReactNode): ReactNode {
    if (lectura?.estado === "listo") return ver(lectura.datos)
    if (lectura?.estado === "error") return <p className="aviso aviso-critico">No se pudo leer {que}.</p>
    return (
      <p className="texto-2" role="status">
        Leyendo {que}…
      </p>
    )
  }

  const t = listo(temas)
  const resumen = listo(percepcionGeneral)
  // La cabecera cuenta lo mismo que la tarjeta de percepción (con el municipio, si lo hay).
  const percepcionesActor = enDice || enFlancos ? (listo(percepcionActor)?.total ?? null) : resumen ? (resumen.resumen.find((r) => r.sobre === actor)?.total ?? 0) : null
  const hoy = iso(new Date())
  const fallos = [
    [temas, "los temas"],
    [percepcionGeneral, "la percepción"],
    [alertas, "las alertas"],
  ]
    .filter(([l]) => (l as Leida<unknown>)?.estado === "error")
    .map(([, que]) => que as string)
  const avisoComparacion = rival?.estado === "listo" && enFicha !== null && !rival.datos.comparabilidad.comparable ? rival.datos.comparabilidad.texto : null
  const elegir = (clave: string) => {
    setElegido(clave)
    setVista("actor")
  }

  const interruptor = (
    <div className="ento-modo" role="group" aria-label="Modo de la pantalla">
      <button type="button" aria-pressed={!lectura} onClick={() => setLectura(false)}>
        Pantalla completa
      </button>
      <button type="button" aria-pressed={lectura} onClick={() => setLectura(true)}>
        Modo lectura
      </button>
    </div>
  )

  if (lectura) {
    return (
      <section className="enc ento ento-en-lectura" aria-label="Entorno político">
        {interruptor}
        {mostrar(resumenLectura, "el resumen", (l) => (
          <ModoLectura l={l} nombre={nombre} catalogo={catalogo} />
        ))}
      </section>
    )
  }

  return (
    <section className="enc ento" aria-label="Entorno político">
      {interruptor}
      {opciones.estado === "error" && <p className="aviso aviso-critico">No se pudo leer el catálogo de actores.</p>}
      {fallos.length > 0 && <p className="aviso aviso-critico">No se pudo leer {fallos.join(", ")}. Lo que depende de eso queda vacío.</p>}
      <Portada temas={t} percepcion={resumen} alertas={listo(alertas)} catalogo={catalogo} nombre={nombre} ir={elegir} />
      <p className="ento-sec-ceja">Contendientes · elige uno para leer lo que dice, lo que dicen de él, sus propuestas y sus cifras</p>
      <Tarjetas temas={t} percepcion={resumen} candidato={candidato} elegido={porActor ? actor : null} elegir={elegir} nombre={nombre} />

      <div className="ento-herramientas ento-fija">
        <div className="conv-vistas" role="group" aria-label="Vista">
          <button type="button" aria-pressed={porActor} onClick={() => setVista("actor")}>
            Por actor
          </button>
          <button type="button" aria-pressed={general} onClick={() => setVista("conversacion")}>
            Toda la conversación
          </button>
        </div>
        <div className="enc-selectores ent-actor ento-filtros">
          {!sinPeriodo && <SelectorPeriodo valor={eleccion} cambiar={cambiarPeriodo} ventana="Ventana de la campaña" />}
          {conMunicipio && <SelectorMunicipio valor={municipio} cambiar={setMunicipio} catalogo={catalogo} />}
          {per === null && !sinPeriodo && <span className="ento-nota">Completa el periodo (desde y hasta, en orden); mientras, se ve el anterior.</span>}
        </div>
      </div>

      {porActor ? (
        <>
          {actor !== null && (
            <CabeceraActor
              nombre={nombre(actor)}
              candidato={!esRival}
              m={listo(menciones)}
              propuestas={t ? propuestasDe(t, actor) : null}
              percepciones={percepcionesActor}
              aviso={avisoComparacion}
            />
          )}
          <Tabs.Root value={pestana} onValueChange={(v) => setPestana(v as Pestana)}>
            <Tabs.List className="terr-pestanas enc-pestanas ento-pestanas" aria-label="Secciones del entorno político">
              <Tabs.Trigger value="dice">Lo que se dice</Tabs.Trigger>
              <Tabs.Trigger value="flancos">Flancos</Tabs.Trigger>
              <Tabs.Trigger value="propuestas">Propuestas</Tabs.Trigger>
              {esRival && <Tabs.Trigger value="rival">Ficha del rival</Tabs.Trigger>}
              <Tabs.Trigger value="trayectoria">Trayectoria</Tabs.Trigger>
              <Tabs.Trigger value="verificador">Verificador de cifras</Tabs.Trigger>
            </Tabs.List>
            <Tabs.Content value="dice" className="enc-contenido">
              {mostrar(menciones, "lo que se dice", (m) => (
                <LoQueSeDice key={actor} m={m} percepcion={listo(percepcionActor)} catalogo={catalogo} nombre={nombre} revision={revision} />
              ))}
            </Tabs.Content>
            <Tabs.Content value="flancos" className="enc-contenido">
              {actor !== null && (
                <Flancos
                  quien={nombre(actor)}
                  actor={actor}
                  cifras={listo(consistencia)?.cifras ?? null}
                  fallo={consistencia?.estado === "error" || percepcionActor?.estado === "error" ? "No se pudo leer todo lo de esta pestaña." : null}
                  citas={listo(consistencia)?.citas ?? {}}
                  percepcion={listo(percepcionActor)}
                  temas={t}
                  catalogo={catalogo}
                  nombre={nombre}
                  irAlVerificador={() => setPestana("verificador")}
                />
              )}
            </Tabs.Content>
            <Tabs.Content value="propuestas" className="enc-contenido">
              {mostrar(propuestas, "las propuestas", (p) => (
                <>
                  <PropuestasDe p={p} catalogo={catalogo} nombre={actor ? nombre(actor) : ""} revision={revision} />
                  {t && <LadoALado t={t} nombre={nombre} elegir={elegir} />}
                </>
              ))}
            </Tabs.Content>
            {esRival && (
              <Tabs.Content value="rival" className="enc-contenido">
                {mostrar(rival, "la ficha del rival", (r) =>
                  mostrar(actividad, "la actividad del rival", (a) => (
                    <FichaDelRival
                      r={r}
                      a={a}
                      temas={t}
                      catalogo={catalogo}
                      nombre={nombre}
                      exportar={() => navegar?.(`/entregables?tipo=ficha_rival&actor=${encodeURIComponent(r.actor)}`)}
                      frases={listo(menciones)?.recientes_dice}
                      revision={revision}
                    />
                  )),
                )}
              </Tabs.Content>
            )}
            <Tabs.Content value="trayectoria" className="enc-contenido">
              {mostrar(trayectoria, "la trayectoria", (x) => (
                <Trayectoria key={actor} t={x} hoy={hoy} />
              ))}
            </Tabs.Content>
            <Tabs.Content value="verificador" className="enc-contenido">
              {mostrar(consistencia, "las cifras", (c) => (
                <Verificador key={actor} cifras={c.cifras} porEstado={c.por_estado} citas={c.citas} />
              ))}
            </Tabs.Content>
          </Tabs.Root>
        </>
      ) : (
        <Tabs.Root value={seccion} onValueChange={(v) => setSeccion(v as Seccion)}>
          <Tabs.List className="terr-pestanas enc-pestanas ento-pestanas" aria-label="Secciones de toda la conversación">
            <Tabs.Trigger value="percepcion">Percepción</Tabs.Trigger>
            <Tabs.Trigger value="alertas">Alertas</Tabs.Trigger>
            <Tabs.Trigger value="temas">Temas</Tabs.Trigger>
            <Tabs.Trigger value="narrativas">Narrativas</Tabs.Trigger>
            <Tabs.Trigger value="volumen">Volumen</Tabs.Trigger>
          </Tabs.List>
          <Tabs.Content value="percepcion" className="enc-contenido">
            {mostrar(municipio ? percepcionMunicipio : percepcionGeneral, "la percepción", (p) => (
              <PestanaPercepcion p={p} detalle={listo(percepcionSobre)} sobre={sobre} elegir={setSobre} catalogo={catalogo} />
            ))}
          </Tabs.Content>
          <Tabs.Content value="alertas" className="enc-contenido">
            {mostrar(alertas, "las alertas", (a) => (
              <AlertasSemana a={a} catalogo={catalogo} nombre={nombre} />
            ))}
          </Tabs.Content>
          <Tabs.Content value="temas" className="enc-contenido">
            {mostrar(temas, "los temas", (x) => (
              <MatrizTemas t={x} nombre={nombre} />
            ))}
          </Tabs.Content>
          <Tabs.Content value="narrativas" className="enc-contenido">
            {mostrar(narrativas, "las narrativas", (n) => (
              <TablaNarrativas n={n} catalogo={catalogo} nombre={nombre} hoy={hoy} />
            ))}
          </Tabs.Content>
          <Tabs.Content value="volumen" className="enc-contenido">
            {mostrar(volumen, "el conteo de notas", (v) => (
              <PestanaVolumen v={v} />
            ))}
          </Tabs.Content>
        </Tabs.Root>
      )}
    </section>
  )
}
