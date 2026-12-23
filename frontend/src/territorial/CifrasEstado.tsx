/**
 * «Zacatecas en cifras» (C-09, 13 nov 2026; maqueta aprobada por el usuario): unas cuantas cifras del estado,
 * cada una con su fuente, y «Ver ficha completa» para la ficha estatal por ámbitos. Solo muestra lo que tiene
 * dato (R11): una cifra sin dato no se pinta. Las cifras salen de `/api/ficha/32` y de los resultados estatales;
 * aquí no se calcula nada.
 *
 * C-26 (14 nov 2026, a pedido del usuario): ya no va arriba del panel de cada capa. Es una ventana aparte que se
 * abre con el botón «Zacatecas en cifras» de las herramientas, con el estado seleccionado, en cualquier capa.
 */
import type { crearCliente } from "../api/cliente"
import { useResultado } from "../electoral/datos"
import { etiquetaEleccion, formatearPorcentaje, nombreColumna } from "../electoral/formato"
import { useFicha } from "./datos"
import { formatearValor } from "./formato"
import { Icono } from "./Icono"

type Api = ReturnType<typeof crearCliente>

export const ESTADO = "32"
const UN_DECIMAL = new Intl.NumberFormat("es-MX", { maximumFractionDigits: 1 })

/** Las cifras de la tarjeta, en orden; el texto completa la cifra («1,681,468 personas en…»). */
export const DESTACADAS: { clave: string; texto: string; formato?: (valor: string) => string }[] = [
  { clave: "I-001.POBTOT", texto: "personas en viviendas habitadas" },
  { clave: "I-020", texto: "del valor de la economía estatal es minería" },
  // CE166 de Banxico: millones de dólares por trimestre.
  { clave: "I-061", texto: "millones de dólares de remesas en el trimestre", formato: (v) => UN_DECIMAL.format(Number(v)) },
  { clave: "I-090.PCN_VPH_INTER", texto: "de las viviendas tienen internet" },
]

interface Tarjeta {
  clave: string
  valor: string
  texto: string
  detalle: string
}

export function CifrasEstado({ api, verFicha, cerrar }: { api: Api; verFicha: () => void; cerrar: () => void }) {
  const ficha = useFicha(api, ESTADO)
  const resultado = useResultado(api, "estado", ESTADO)

  const tarjetas: Tarjeta[] = []
  const fuentes = new Set<string>()
  if (ficha?.estado === "listo") {
    const cifras = ficha.datos.ambitos.flatMap((a) => a.temas.flatMap((t) => t.cifras))
    for (const d of DESTACADAS) {
      const cifra = cifras.find((c) => c.indicador.clave === d.clave)
      if (!cifra || cifra.valor === null) continue
      tarjetas.push({
        clave: d.clave,
        valor: d.formato ? d.formato(cifra.valor) : formatearValor(cifra.valor, cifra.indicador.unidad),
        texto: d.texto,
        detalle: `${cifra.fuente ?? "sin fuente"} · ${cifra.periodo}`,
      })
      fuentes.add(`${cifra.fuente ?? "sin fuente"} ${cifra.periodo}`)
    }
  }
  if (resultado?.estado === "listo") {
    const ultima = [...resultado.datos.elecciones]
      .filter((e) => e.resumen?.participacion)
      .sort((a, b) => b.eleccion.fecha_jornada.localeCompare(a.eleccion.fecha_jornada))[0]
    if (ultima?.resumen) {
      const primero = ultima.resumen.primero ? nombreColumna(ultima.resumen.primero, ultima.eleccion) : null
      tarjetas.push({
        clave: "participacion",
        valor: formatearPorcentaje(ultima.resumen.participacion),
        texto: `de participación en ${etiquetaEleccion(ultima.eleccion)}`,
        detalle: primero ? `Más votado en el estado: ${primero}` : ultima.eleccion.fuente,
      })
      fuentes.add(`${ultima.eleccion.fuente} ${ultima.eleccion.anio}`)
    }
  }
  const cargando = ficha?.estado === "cargando" || resultado?.estado === "cargando"

  return (
    <section
      role="dialog"
      aria-label="Zacatecas en cifras"
      className="terr-ventana terr-cifras superficie"
      data-anclada="false"
      onKeyDown={(e) => e.key === "Escape" && cerrar()}
    >
      <button type="button" className="terr-ventana-cerrar" aria-label="Cerrar" onClick={cerrar}>
        <Icono nombre="cerrar" tamano={16} />
      </button>
      <p className="terr-ventana-ceja">ESTADO</p>
      <h2>Zacatecas en cifras</h2>
      {tarjetas.length === 0 ? (
        <p className="texto-2" role="status">
          {cargando ? "Cargando…" : "Todavía no hay cifras del estado."}
        </p>
      ) : (
        <>
          <ul className="terr-cifras-lista">
            {tarjetas.map((t) => (
              <li key={t.clave} title={t.detalle}>
                <b>{t.valor}</b>
                <span>{t.texto}</span>
                <small>{t.detalle}</small>
              </li>
            ))}
          </ul>
          <p className="terr-fuente">Fuentes: {[...fuentes].join(" · ")}</p>
        </>
      )}
      <button type="button" className="terr-ver-ficha" onClick={verFicha}>
        Ver ficha completa de Zacatecas <Icono nombre="flecha" tamano={14} />
      </button>
    </section>
  )
}
