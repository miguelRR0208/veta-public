/**
 * El mapa único (UI-03 con UI-06 dentro; decisión del usuario del 5 nov, opción B). Pantalla completa, como
 * FIGMA y la CRT (guía de diseño, 3 nov): un solo mapa con su mapa base y un selector «Ver en el mapa» con
 * siete capas:
 *
 * - **Indicadores** (pública): coropleta del indicador elegido en quintiles, panel de ámbitos y ficha.
 * - **Resultados** (pública): la pantalla electoral de E3 (`electoral/capa.tsx`).
 * - **Lo que se pide** (pública, E11): documentos con señales de demanda de un tema por municipio.
 * - **Segmentos**, **Prioridad** y **Escenarios** (de la campaña, E4), y **Cobertura** (de la campaña, E11).
 *
 * En las capas públicas no se muestra la campaña (decisión del 3 nov); en las de la campaña, la tarjeta dice
 * de qué campaña son los cálculos (RT-05). La ficha del municipio se abre desde cualquier capa.
 *
 * Tres pasos en todas las capas (C-02, 12 nov 2026): al abrir no hay nada seleccionado y el estado conserva el
 * color del mapa base; al seleccionarlo aparecen su contorno, el relieve y los límites municipales, sin color;
 * el color llega al elegir un indicador (o con los datos de la capa elegida). Ya no se abre el indicador por
 * omisión de la campaña.
 *
 * Sin botón «Seleccionar» (C-15, 13 nov 2026): el estado se selecciona al tocarlo en el mapa. Con teclado o lector
 * de pantalla se selecciona eligiendo un indicador o buscándolo en «Buscar un municipio».
 */
import { useMemo, useRef, useState } from "react"

import { crearCliente } from "../api/cliente"
import { CAPAS_DE_CAMPANA, type CapaElectoral, useCapaElectoral } from "../electoral/capa"
import { estiloMapaBase, tiposDisponibles, type TipoMapaBase } from "../mapa/estilos"
import type { CapaMapaBase } from "../mapa/manifiesto"
import {
  type AmbitoMenu,
  useBusqueda,
  useCapas,
  useContorno,
  useFicha,
  useIndicadores,
  useManifiesto,
  useMapa,
} from "./datos"
import { baseDe, textoAproximado } from "./aproximado"
import { CifrasEstado, ESTADO } from "./CifrasEstado"
import { FichaMunicipio } from "./ficha/FichaMunicipio"
import { colores } from "./formato"
import { type CapaVisible, type ColeccionMunicipios, type ColeccionTerritorios, type ControlMapa, MapaTerritorial } from "./MapaTerritorial"
import { PanelCapas } from "./PanelCapas"
import { colorDeCapa, tipoDeCapa, vistaDeCapa } from "./capas"
import {
  AcercaDelMapa,
  Buscador,
  type CapaMapa,
  esEscritorio,
  Herramientas,
  Leyenda,
  MenuFlotante,
  PanelAmbitos,
  SelectorCapa,
  TablaMunicipios,
  VentanaMunicipio,
} from "./Partes"
import "./territorial.css"

interface Props {
  /** Campaña activa: decide el orden de los ámbitos y el indicador por omisión (RF-G-05). */
  campanaId: number | null
  /** Nombre de la campaña activa: se muestra solo en las capas de la campaña. */
  campanaNombre?: string | null
  /** La capa con la que abre (la ruta /electoral abre en «Resultados»). */
  capaInicial?: CapaMapa
  /** Municipio cuya ficha se abre al entrar (por ejemplo, desde la evidencia de un hallazgo, UI-10). */
  fichaInicial?: string | null
  /** Actor con el que abre la capa «Cobertura» (desde UI-07); null = el candidato de la campaña. */
  actorCobertura?: string | null
  /** Tema con el que abre la capa «Lo que se pide» (desde UI-14); null = el de más documentos. */
  temaDemanda?: string | null
  /** Indicador con el que abre el mapa (desde «Mi estado»); si no existe en el catálogo, el mapa abre como siempre. */
  indicadorInicial?: string | null
  navegar: (ruta: string) => void
}

const CAPAS_DEL_ESTILO: Record<TipoMapaBase, ("vectorial" | "relieve" | "satelite")[]> = {
  verde: ["vectorial", "relieve"],
  real: ["satelite", "relieve", "vectorial"],
}

function existe(ambitos: AmbitoMenu[], clave: string): boolean {
  return ambitos.some((a) => a.temas.some((t) => t.indicadores.some((i) => i.clave === clave)))
}

/** Los municipios del contorno, sin clase: se dibujan sin color hasta que se elige un indicador. */
function sinIndicador(municipios: ColeccionTerritorios): ColeccionMunicipios {
  return {
    type: "FeatureCollection",
    features: municipios.features.map((f) => ({ ...f, properties: { ...f.properties, clase: null } })),
  }
}

export function VistaTerritorial({
  campanaId,
  campanaNombre = null,
  capaInicial = "indicadores",
  fichaInicial = null,
  actorCobertura = null,
  temaDemanda = null,
  indicadorInicial = null,
  navegar,
}: Props) {
  const api = useMemo(() => crearCliente(), [])
  const control = useRef<ControlMapa>(null)
  const [capa, setCapa] = useState<CapaMapa>(capaInicial)
  const enIndicadores = capa === "indicadores"

  const indicadores = useIndicadores(api, campanaId)
  const ambitos = indicadores.estado === "listo" ? indicadores.datos : null

  // El estado se selecciona antes de pintar nada (C-02); abrir una ficha lo selecciona.
  // Desde «Mi estado» (`?indicador=`) el estado se selecciona y se abre ese indicador, si el catálogo lo tiene.
  // Lo que el usuario elija o limpie después manda (undefined = todavía no ha elegido).
  const desdeLaDireccion = ambitos && indicadorInicial && existe(ambitos, indicadorInicial) ? indicadorInicial : null
  const [estadoElegido, setEstadoActivo] = useState<boolean | undefined>(undefined)
  const estadoActivo = estadoElegido ?? (fichaInicial !== null || desdeLaDireccion !== null)
  const lecturaContorno = useContorno(api)
  const contorno = lecturaContorno.estado === "listo" ? lecturaContorno.datos : null
  const [indicadorElegido, setIndicador] = useState<string | null | undefined>(undefined)
  const indicador = indicadorElegido === undefined ? desdeLaDireccion : indicadorElegido
  const lectura = useMapa(api, enIndicadores && estadoActivo ? indicador : null)
  const mapa = lectura?.estado === "listo" ? lectura.datos : null

  const manifiesto = useManifiesto()
  const tipos = manifiesto ? tiposDisponibles(manifiesto) : []
  const [tipo, setTipo] = useState<TipoMapaBase>("verde")
  const tipoActual: TipoMapaBase | null = tipos.includes(tipo) ? tipo : (tipos[0] ?? null)
  const estiloBase = useMemo(
    () => (manifiesto && tipoActual ? estiloMapaBase(tipoActual, manifiesto, window.location.origin) : null),
    [manifiesto, tipoActual],
  )
  const creditos: CapaMapaBase[] = manifiesto && tipoActual
    ? CAPAS_DEL_ESTILO[tipoActual].flatMap((c) => manifiesto.capas[c] ?? [])
    : []
  const hayRelieve = manifiesto?.capas.relieve !== undefined

  const [relieve, setRelieve] = useState(true)
  const [limites, setLimites] = useState(true)
  const [distritos, setDistritos] = useState(false)
  const [seleccion, setSeleccion] = useState<{ cvegeo: string; punto: { x: number; y: number } | null } | null>(null)
  const [panelAbierto, setPanelAbierto] = useState(esEscritorio)
  const [fichaDe, setFichaDe] = useState<string | null>(fichaInicial)
  const lecturaFicha = useFicha(api, fichaDe)
  const [buscando, setBuscando] = useState(false)
  const [texto, setTexto] = useState("")
  const resultados = useBusqueda(api, buscando ? texto : "")
  const [tabla, setTabla] = useState(false)
  const [errorMapa, setErrorMapa] = useState<string | null>(null)
  // Panel de capas (E7, Sesión 4): un botón que abre el panel; sin capa elegida, todo visible al 70 %.
  const [panelCapas, setPanelCapas] = useState(false)
  const [visibles, setVisibles] = useState<Record<string, boolean>>({})
  const [opacidades, setOpacidades] = useState<Record<string, number>>({})
  const lecturaCapas = useCapas(api)
  const capasApi = lecturaCapas.estado === "listo" ? lecturaCapas.datos : null
  const capasVisibles: CapaVisible[] = (capasApi ?? []).flatMap((c) => {
    const vista = vistaDeCapa(c)
    if (!vista) return []
    return [
      {
        id: c.capa,
        url: `pmtiles://${window.location.origin}${c.url}`,
        tipo: tipoDeCapa(c.capa),
        color: colorDeCapa(c.capa),
        opacidad: (opacidades[c.capa] ?? 70) / 100,
        visible: visibles[c.capa] ?? true,
      },
    ]
  })

  // Seleccionar el estado enciende también el relieve y los límites (C-15): así los botones de la derecha nunca
  // dicen algo distinto de lo que muestra el mapa, aunque se hayan apagado antes de seleccionarlo.
  const seleccionarEstado = () => {
    if (estadoActivo) return
    setEstadoActivo(true)
    setRelieve(true)
    setLimites(true)
  }

  const verFicha = (cvegeo: string) => {
    seleccionarEstado()
    setFichaDe(cvegeo)
    setSeleccion(null)
    setPanelAbierto(true)
  }

  // «Zacatecas en cifras» (C-09): ventana aparte que se abre con su botón de las herramientas (C-26).
  const [cifras, setCifras] = useState(false)

  const electoral = useCapaElectoral({
    api,
    capa: enIndicadores ? null : (capa as CapaElectoral),
    hayCampana: campanaId !== null,
    distritos,
    panelAbierto,
    alternarPanel: () => setPanelAbierto(!panelAbierto),
    tablaAbierta: tabla,
    cerrarTabla: () => setTabla(false),
    verFicha,
    enfocar: (cvegeo) => control.current?.enfocar(cvegeo),
    navegar,
    actorCobertura,
    temaDemanda,
  })

  const coloresClases = useMemo(() => colores(mapa?.metadatos.leyenda.cortes.length ?? 0), [mapa])
  const municipios = useMemo<ColeccionMunicipios | null>(() => {
    if (!estadoActivo) return null
    if (mapa) return mapa as unknown as ColeccionMunicipios
    if (indicador === null && contorno) return sinIndicador(contorno.municipios as ColeccionTerritorios)
    return null
  }, [estadoActivo, mapa, indicador, contorno])

  // C-07: el total del municipio elegido para «≈ N viviendas»; se lee solo con un municipio en la ventana.
  const base = baseDe(mapa?.metadatos.indicador)
  const lecturaBase = useMapa(api, enIndicadores && seleccion && base ? base.clave : null)
  const totalSeleccion =
    lecturaBase?.estado === "listo" && seleccion
      ? (lecturaBase.datos.features.find((f) => f.properties.cvegeo === seleccion.cvegeo)?.properties.valor ?? null)
      : null
  const valorSeleccion = seleccion ? (mapa?.features.find((f) => f.properties.cvegeo === seleccion.cvegeo)?.properties.valor ?? null) : null
  const aproximadoSeleccion = textoAproximado(valorSeleccion, totalSeleccion, base)

  const nombreSeleccion = seleccion
    ? (contorno?.municipios.features.find((f) => f.properties.cvegeo === seleccion.cvegeo)?.properties.nombre ?? null)
    : null

  const cambiarCapa = (nueva: CapaMapa) => {
    setCapa(nueva)
    setSeleccion(null)
    setTabla(false)
  }

  // Limpiar quita la ficha, la selección y el indicador; si ya no había nada, deselecciona el estado (C-02).
  const limpiar = () => {
    const habiaAlgo =
      fichaDe !== null || seleccion !== null || (enIndicadores ? indicador !== null : electoral.seleccionado !== null)
    setFichaDe(null)
    setSeleccion(null)
    setCifras(false)
    setBuscando(false)
    setTexto("")
    if (enIndicadores) setIndicador(null)
    else electoral.limpiar()
    if (!habiaAlgo) setEstadoActivo(false)
  }

  const ficha =
    fichaDe === null
      ? null
      : {
          volver: () => setFichaDe(null),
          textoVolver: enIndicadores ? "Volver a ámbitos" : "Volver a la capa",
          contenido:
            lecturaFicha?.estado === "listo" ? (
              <FichaMunicipio api={api} ficha={lecturaFicha.datos} campanaId={campanaId} navegar={navegar} />
            ) : lecturaFicha?.estado === "error" ? (
              <p className="aviso aviso-critico">No se pudo leer la ficha.</p>
            ) : (
              <p className="texto-2" role="status">
                Cargando la ficha…
              </p>
            ),
        }

  const deCampana = !enIndicadores && CAPAS_DE_CAMPANA.includes(capa as CapaElectoral)

  return (
    <div className={enIndicadores ? "territorial" : "territorial electoral"}>
      <MapaTerritorial
        ref={control}
        estiloBase={estiloBase}
        municipios={enIndicadores ? municipios : estadoActivo ? electoral.zonas : null}
        contornos={enIndicadores || !estadoActivo ? null : electoral.contornos}
        entidades={(contorno?.entidades as ColeccionTerritorios | undefined) ?? null}
        estadoActivo={estadoActivo}
        relleno={!enIndicadores || mapa !== null}
        onSeleccionarEstado={seleccionarEstado}
        claveEncuadre={enIndicadores ? undefined : electoral.claveEncuadre}
        etiqueta={enIndicadores ? undefined : electoral.etiqueta}
        coloresClases={enIndicadores ? coloresClases : electoral.colores}
        tramas={enIndicadores ? [] : electoral.tramas}
        relieve={relieve && hayRelieve && estadoActivo}
        limites={limites && estadoActivo}
        seleccionado={enIndicadores ? (seleccion?.cvegeo ?? fichaDe) : (electoral.seleccionado ?? fichaDe)}
        capas={enIndicadores ? capasVisibles : undefined}
        onSeleccionar={(clave, punto) =>
          enIndicadores ? setSeleccion(clave ? { cvegeo: clave, punto } : null) : electoral.seleccionar(clave, punto)
        }
        onError={setErrorMapa}
      />

      <div className="terr-izquierda">
        <MenuFlotante navegar={navegar} actual="/territorial" />
        <SelectorCapa capa={capa} elegir={cambiarCapa} campana={deCampana ? campanaNombre : null} />
        {(enIndicadores || ficha) && (
          <PanelAmbitos
            ambitos={ambitos}
            error={indicadores.estado === "error"}
            indicador={indicador}
            elegir={(clave) => {
              seleccionarEstado()
              setIndicador(clave)
              setSeleccion(null)
            }}
            abierto={panelAbierto}
            alternar={() => setPanelAbierto(!panelAbierto)}
            ficha={ficha}
          />
        )}
        {!enIndicadores && !ficha && electoral.izquierda}
        {enIndicadores && <AcercaDelMapa mapa={mapa} capas={creditos} />}
      </div>

      <Herramientas
        botones={[
          { icono: "buscar", etiqueta: "Buscar un municipio", accion: () => setBuscando(!buscando), presionado: buscando },
          {
            icono: "cifras",
            etiqueta: "Zacatecas en cifras",
            accion: () => setCifras(!cifras),
            presionado: cifras && estadoActivo,
            desactivado: !estadoActivo,
          },
          { icono: "norte", etiqueta: "Orientar al norte", accion: () => control.current?.alNorte() },
          {
            icono: "estilo",
            etiqueta: tipoActual === "real" ? "Cambiar a mapa verde" : "Cambiar a imagen satelital",
            accion: () => setTipo(tipoActual === "real" ? "verde" : "real"),
            desactivado: tipos.length < 2,
          },
          // Relieve y límites son del estado: sin estado seleccionado no hay nada que encender (C-15).
          {
            icono: "relieve",
            etiqueta: "Relieve",
            accion: () => setRelieve(!relieve),
            presionado: relieve && hayRelieve && estadoActivo,
            desactivado: !hayRelieve || !estadoActivo,
          },
          {
            icono: "limites",
            etiqueta: "Límites municipales",
            accion: () => setLimites(!limites),
            presionado: limites && estadoActivo,
            desactivado: !estadoActivo,
          },
          ...(enIndicadores
            ? []
            : [{ icono: "distritos" as const, etiqueta: "Distritos locales", accion: () => setDistritos(!distritos), presionado: distritos }]),
          { icono: "centrar", etiqueta: "Restaurar la vista", accion: () => control.current?.restaurarVista() },
          {
            icono: "tabla",
            etiqueta: "Ver como tabla",
            accion: () => setTabla(true),
            desactivado: enIndicadores ? !mapa : !electoral.hayTabla,
          },
          { icono: "limpiar", etiqueta: "Limpiar selección", accion: limpiar },
          ...(enIndicadores
            ? [{ icono: "capas" as const, etiqueta: "Capas del mapa", accion: () => setPanelCapas(true), presionado: panelCapas }]
            : []),
        ]}
      />

      {enIndicadores && (
        <PanelCapas
          abierto={panelCapas}
          alCerrar={() => setPanelCapas(false)}
          capas={capasApi}
          error={lecturaCapas.estado === "error"}
          visibles={visibles}
          opacidades={opacidades}
          alCambiarVisible={(capa, visible) => setVisibles((v) => ({ ...v, [capa]: visible }))}
          alCambiarOpacidad={(capa, opacidad) => setOpacidades((o) => ({ ...o, [capa]: opacidad }))}
        />
      )}

      {buscando && (
        <Buscador
          texto={texto}
          cambiar={setTexto}
          resultados={resultados}
          cerrar={() => setBuscando(false)}
          elegir={(t) => {
            setBuscando(false)
            setTexto("")
            seleccionarEstado()
            if (t.nivel !== "municipio") {
              control.current?.restaurarVista()
              setSeleccion(null)
            } else if (enIndicadores) {
              control.current?.enfocar(t.cvegeo)
              setSeleccion({ cvegeo: t.cvegeo, punto: null })
            } else {
              electoral.seleccionar(t.cvegeo, null)
            }
          }}
        />
      )}

      {enIndicadores && seleccion && nombreSeleccion && (
        <VentanaMunicipio
          nombre={nombreSeleccion}
          propiedades={mapa?.features.find((f) => f.properties.cvegeo === seleccion.cvegeo)?.properties ?? null}
          mapa={mapa}
          punto={seleccion.punto}
          cerrar={() => setSeleccion(null)}
          verFicha={() => verFicha(seleccion.cvegeo)}
          aproximado={aproximadoSeleccion}
        />
      )}
      {!enIndicadores && electoral.ventana}

      {cifras && estadoActivo && (
        <CifrasEstado
          api={api}
          cerrar={() => setCifras(false)}
          verFicha={() => {
            setCifras(false)
            verFicha(ESTADO)
          }}
        />
      )}

      <div className="terr-abajo">
        {enIndicadores && mapa && <Leyenda mapa={mapa} colores={coloresClases} />}
        {enIndicadores && lectura?.estado === "error" && (
          <p className="aviso aviso-critico superficie" role="alert">
            No se pudo leer el mapa del indicador.
          </p>
        )}
        {!enIndicadores && estadoActivo && electoral.abajo}
        {errorMapa && (
          <p className="aviso aviso-critico superficie" role="alert">
            {errorMapa}
          </p>
        )}
      </div>

      {creditos.length > 0 && (
        <p className="terr-creditos">{creditos.map((c) => c.atribucion).join(" · ")}</p>
      )}

      {enIndicadores && mapa && <TablaMunicipios mapa={mapa} abierta={tabla} cerrar={() => setTabla(false)} />}
      {!enIndicadores && electoral.tabla}
    </div>
  )
}

