/**
 * Datos del tablero de Panorama (dic 2026): tres modos sobre datos públicos agregados, sin campaña.
 *
 * - «Un municipio»: la ficha del municipio (`/api/ficha/{cvegeo}`) da las cifras vigentes y la franja de los 58;
 *   la evolución se pide al pulsar «Ver gráficas» (`/api/tablero/series/{cvegeo}`), solo de lo elegido.
 * - «Comparar municipios»: el comparador (`/api/comparar`), igual que la pantalla `/comparar`.
 * - «Todos los municipios por indicador»: `/api/tablero/indicador/{clave}?series=true`.
 *
 * Nada se pide ni se dibuja hasta que el usuario elige y pulsa «Ver gráficas» (tope de 12 a la vez).
 */
import type { crearCliente, Esquemas } from "../api/cliente"
import { type Lectura, usePorClave } from "../territorial/datos"

type Api = ReturnType<typeof crearCliente>
export type MunicipioTablero = Esquemas["MunicipioListaTableroSalida"]
export type IndicadorPorMunicipios = Esquemas["IndicadorPorMunicipiosSalida"]
export type SerieIndicador = Esquemas["SerieIndicadorSalida"]
export type SerieTablero = Esquemas["SerieTableroSalida"]

/** Las gráficas que se dibujan a la vez (decisión del 7 dic 2026). */
export const TOPE_GRAFICAS = 12
/** Municipio por omisión: Fresnillo, caso de demostración (nunca límite de los datos). */
export const MUNICIPIO_INICIAL = "32010"
export const ENTIDAD = "32"
export const POBLACION = "I-001.POBTOT"
export const LETRAS = ["A", "B", "C", "D"] as const
export const MAX_COMPARAR = 4

/** Un indicador en el panel izquierdo. */
export interface IndicadorPanel {
  clave: string
  nombre: string
  unidad: string
}
export interface TemaPanel {
  clave: string
  nombre: string
  indicadores: IndicadorPanel[]
}
export interface AmbitoPanel {
  clave: string
  nombre: string
  temas: TemaPanel[]
}

/** Unidades que son totales: comparar un municipio con el total del estado no dice nada. */
const TOTALES = new Set(["personas", "conteo", "hectareas", "viviendas", "hogares"])
export const esTotal = (unidad: string) => TOTALES.has(unidad)

const sinAcentos = (texto: string) => texto.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase().trim()

/** Los ámbitos y temas con solo los indicadores que traen cada palabra (en su nombre, tema o ámbito). */
export function filtrarPanel(ambitos: AmbitoPanel[], texto: string): AmbitoPanel[] {
  const palabras = sinAcentos(texto).split(/\s+/).filter(Boolean)
  if (palabras.length === 0) return ambitos
  return ambitos
    .map((a) => ({
      ...a,
      temas: a.temas
        .map((t) => ({
          ...t,
          indicadores: t.indicadores.filter((i) => {
            const donde = sinAcentos(`${i.nombre} ${t.nombre} ${a.nombre}`)
            return palabras.every((p) => donde.includes(p))
          }),
        }))
        .filter((t) => t.indicadores.length > 0),
    }))
    .filter((a) => a.temas.length > 0)
}

/** El primer indicador de cada tema (la selección por omisión). */
export function unoPorTema(ambitos: AmbitoPanel[]): string[] {
  return ambitos.flatMap((a) => a.temas.map((t) => t.indicadores[0]?.clave).filter((c): c is string => c !== undefined))
}

/** El panel de un municipio: los ámbitos de su ficha con los indicadores que tienen cifra en él. */
export function panelDeFicha(ambitos: Esquemas["AmbitoFichaSalida"][]): AmbitoPanel[] {
  return ambitos
    .map((a) => ({
      clave: a.clave,
      nombre: a.nombre,
      temas: a.temas
        .map((t) => ({
          clave: t.clave,
          nombre: t.nombre,
          indicadores: t.cifras.map((c) => ({ clave: c.indicador.clave, nombre: c.indicador.nombre, unidad: c.indicador.unidad })),
        }))
        .filter((t) => t.indicadores.length > 0),
    }))
    .filter((a) => a.temas.length > 0)
}

/**
 * El panel de todo el catálogo (comparar y «todos los municipios»): solo indicadores con cifra **municipal**
 * (`municipales`); los que solo existen para el estado darían 58 barras vacías. Sin la lista, los que tienen datos.
 */
export function panelDeMenu(ambitos: Esquemas["AmbitoMenuSalida"][], municipales: ReadonlySet<string> | null = null): AmbitoPanel[] {
  return ambitos
    .map((a) => ({
      clave: a.clave,
      nombre: a.nombre,
      temas: a.temas
        .map((t) => ({
          clave: t.clave,
          nombre: t.nombre,
          indicadores: t.indicadores.filter((i) => i.con_datos && (municipales === null || municipales.has(i.clave))).map((i) => ({ clave: i.clave, nombre: i.nombre, unidad: i.unidad })),
        }))
        .filter((t) => t.indicadores.length > 0),
    }))
    .filter((a) => a.temas.length > 0)
}

/** Igualdad de dos selecciones sin importar el orden («Ver» contra «Actualizar gráficas»). */
export function mismaSeleccion(a: readonly string[] | null, b: readonly string[]): boolean {
  if (a === null || a.length !== b.length) return false
  const conjunto = new Set(a)
  return b.every((x) => conjunto.has(x))
}

/** «12.º de 58»; sin lugar, nada. */
export function textoLugar(lugar: number | null | undefined, total: number | null | undefined): string | null {
  if (lugar === null || lugar === undefined || !total) return null
  return `${lugar}.º de ${total}`
}

/** Texto decimal de la API como número; vacío o inválido, `null`. */
export function numero(valor: string | null | undefined): number | null {
  if (valor === null || valor === undefined || valor === "") return null
  const n = Number(valor)
  return Number.isFinite(n) ? n : null
}

/** Lista de los municipios de la entidad (una vez). */
export function useMunicipios(api: Api): Lectura<MunicipioTablero[]> {
  return usePorClave("municipios", () => api.GET("/api/tablero/municipios").then(({ data }) => data))
}

/** Claves de los indicadores con cifra municipal (una vez). */
export function useIndicadoresMunicipales(api: Api): Lectura<string[]> {
  return usePorClave("municipales", () => api.GET("/api/tablero/indicadores").then(({ data }) => data))
}

/** Evolución de lo elegido en un territorio; `null` hasta que se pulsa «Ver gráficas». */
export function useSeries(api: Api, cvegeo: string, claves: readonly string[] | null): Lectura<SerieIndicador[]> | null {
  const clave = claves && claves.length > 0 ? `${cvegeo}|${claves.join(",")}` : null
  const lectura = usePorClave(clave, (c) =>
    c === null
      ? null
      : api
          .GET("/api/tablero/series/{cvegeo}", { params: { path: { cvegeo }, query: { indicadores: (claves ?? []).join(",") } } })
          .then(({ data }) => data),
  )
  return clave === null ? null : lectura
}

/** Un indicador en todos los municipios, con su evolución; `null` sin indicador elegido. */
export function useIndicadorMunicipios(api: Api, indicador: string | null): Lectura<IndicadorPorMunicipios> | null {
  const lectura = usePorClave(indicador, (c) =>
    c === null
      ? null
      : api.GET("/api/tablero/indicador/{clave}", { params: { path: { clave: c }, query: { series: true } } }).then(({ data }) => data),
  )
  return indicador === null ? null : lectura
}
