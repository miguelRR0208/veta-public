/**
 * Datos sintéticos de «Mi estado» (UI-15) para las pruebas de unidad y de extremo a extremo. Ninguna cifra
 * es real: el estado, sus municipios y sus valores son inventados.
 */

const tarjeta = (clave: string, subtema: string, cambios: Record<string, unknown> = {}) => ({
  clave,
  subtema,
  titulo: `Gráfica ${clave}`,
  subtitulo: `Bajada de ${clave}`,
  tipo: "barras_h",
  eje: "categoria",
  color: "tema",
  unidad: "%",
  ancho: 6,
  alto_px: 300,
  nivel: "estado",
  nota: null,
  con_datos: true,
  con_lectura: false,
  mapa_indicador: null,
  motivo_sin_dato: null,
  ...cambios,
})

const titular = (indicador: string, etiqueta: string, valor: string, cambios: Record<string, unknown> = {}) => ({
  indicador,
  etiqueta,
  valor,
  unidad: "porcentaje",
  periodo: "2025",
  fuente: "FUENTE-A",
  fecha_corte: "2025-10-15",
  dato_id: 1,
  marcas: [],
  es_reserva: false,
  ...cambios,
})

export const INDICE = {
  entidad: { cvegeo: "32", nombre: "Estado Ejemplo", municipios: 3 },
  indicador_poblacion: "I-001.POBTOT",
  poblacion: titular("I-001.POBTOT", "Población", "1234567", { unidad: "personas" }),
  temas: [
    {
      clave: "seguridad",
      titulo: "Seguridad",
      icono: "escudo",
      ambito: "Seguridad, justicia y derechos humanos",
      titular: titular("I-900.A", "Hogares con el dato de ejemplo", "12.5", { es_reserva: true }),
      resumen: { periodo: "2025", texto: "Resumen de ejemplo del tema: la cifra más alta es la del delito A." },
      subtemas: [
        {
          clave: "seguridad-st0",
          titulo: "Victimización",
          descripcion: "Lo que dice la gente",
          icono: "escudo",
          tarjetas: [
            tarjeta("delitos", "seguridad-st0", { ancho: 7, nota: "Nota de ejemplo de la tarjeta.", con_lectura: true }),
            tarjeta("victimas", "seguridad-st0", { ancho: 5, con_datos: false, motivo_sin_dato: "En espera de los tabulados de ejemplo." }),
          ],
        },
        {
          clave: "seguridad-st1",
          titulo: "Delitos registrados",
          descripcion: null,
          icono: "doc",
          tarjetas: [tarjeta("carpetas", "seguridad-st1", { ancho: 12, tipo: "lineas", eje: "periodo", unidad: "carpetas", nivel: "municipio", mapa_indicador: "I-900.C" })],
        },
      ],
    },
    {
      clave: "bienestar",
      titulo: "Bienestar",
      icono: "corazon",
      ambito: "Desarrollo social",
      titular: null,
      resumen: null,
      subtemas: [
        {
          clave: "bienestar-st0",
          titulo: "Programas",
          descripcion: "Monto por programa",
          icono: "corazon",
          tarjetas: [tarjeta("programas", "bienestar-st0", { ancho: 12, con_datos: false, motivo_sin_dato: "La fuente está por definir." })],
        },
      ],
    },
    {
      clave: "poblacion",
      titulo: "Población",
      icono: "personas",
      ambito: "Población y territorio",
      titular: titular("I-900.B", "Población del grupo de ejemplo", "48.2"),
      resumen: null,
      subtemas: [
        {
          clave: "poblacion-st0",
          titulo: "Estructura",
          descripcion: "Cuántos somos",
          icono: "personas",
          tarjetas: [tarjeta("piramide", "poblacion-st0", { ancho: 12, tipo: "piramide", color: "sexo", alto_px: 400, nivel: "municipio" })],
        },
      ],
    },
  ],
}

const datos = (clave: string, cambios: Record<string, unknown>) => {
  const base = INDICE.temas.flatMap((t) => t.subtemas.flatMap((st) => st.tarjetas)).find((t) => t.clave === clave)
  const { con_datos: conDatos, motivo_sin_dato: motivo, ...resto } = base ?? tarjeta(clave, "")
  return {
    ...resto,
    centro: null,
    maximo: null,
    categorias: [],
    variantes: [],
    marcas: [],
    notas_de_serie: [],
    fuentes: conDatos ? ["FUENTE-A"] : [],
    fecha_corte: conDatos ? "2025-10-15" : null,
    motivo_sin_dato: motivo,
    lectura: null,
    ...cambios,
  }
}

export const SECCIONES: Record<string, unknown> = {
  seguridad: {
    clave: "seguridad",
    titulo: "Seguridad",
    entidad: INDICE.entidad,
    tarjetas: [
      datos("delitos", {
        categorias: ["Delito A", "Delito B", "Delito C"],
        variantes: [
          { periodo: "2025", series: [{ nombre: "2025", datos: ["41.5", null, "7"], dato_ids: [11, null, 13] }] },
          { periodo: "2023", series: [{ nombre: "2023", datos: ["38", "12.25", "9"], dato_ids: [21, 22, 23] }] },
        ],
        marcas: ["precision_baja", "preliminar"],
        notas_de_serie: ["Cifras preliminares de la fuente: 2025."],
        lectura: { periodo: "2025", texto: "El delito A es el más frecuente en el estado.", cifra: "41.5", cifra_texto: "41.5 %", etiqueta: "del total corresponde al delito A" },
      }),
      datos("victimas", {}),
      datos("carpetas", {
        categorias: ["2023", "2024", "2025"],
        variantes: [
          {
            periodo: null,
            series: [
              { nombre: "Delito A", datos: ["900", "850", "1200"], dato_ids: [31, 32, 33] },
              { nombre: "Delito B", datos: [null, "40", "55"], dato_ids: [null, 35, 36] },
            ],
          },
        ],
        notas_de_serie: ["La serie empieza en 2023: antes cambió la metodología y las cifras no son comparables."],
      }),
    ],
  },
  poblacion: {
    clave: "poblacion",
    titulo: "Población",
    entidad: INDICE.entidad,
    tarjetas: [
      datos("piramide", {
        categorias: ["0-4", "5-9"],
        variantes: [
          {
            periodo: "2025",
            series: [
              { nombre: "Hombres", datos: ["4.1", "4.4"], dato_ids: [41, 42] },
              { nombre: "Mujeres", datos: ["3.9", "4.2"], dato_ids: [43, 44] },
            ],
          },
        ],
      }),
    ],
  },
}

const cuadro = (x: number) => ({
  type: "MultiPolygon",
  coordinates: [[[[x, 23], [x + 1, 23], [x + 1, 24], [x, 24], [x, 23]]]],
})
const municipio = (cvegeo: string, nombre: string, x: number, valor: string | null, clase: number | null) => ({
  type: "Feature",
  id: cvegeo,
  geometry: cuadro(x),
  properties: { cvegeo, nombre, valor, clase, lugar_estatal: null, total_lugares: null, marcas: [], dato_id: null },
})

export const MAPA = {
  type: "FeatureCollection",
  features: [
    municipio("32001", "Municipio Uno", -103, "900000", 4),
    municipio("32002", "Municipio Dos", -102, "300000", 2),
    municipio("32003", "Municipio Tres", -101, "34567", 0),
  ],
  metadatos: {
    indicador: { clave: "I-001.POBTOT", nombre: "Población", definicion: "Total de personas", unidad: "personas", denominador: null, sentido: "neutro" },
    periodo: "2025",
    fuente: "FUENTE-A",
    fecha_corte: "2025-10-15",
    fecha_publicacion: null,
    valor_estatal: "1234567",
    metodologia_version: "M-1",
    nota_metodologia: null,
    leyenda: { metodo: "cuantiles", minimo: "34567", cortes: ["34567", "300000", "900000"] },
    marcas: [],
  },
}

/** Lo que respondería la API a una dirección de «Mi estado»; `null` si no es suya (404). */
export function responderEstado(url: URL): unknown {
  if (url.pathname === "/api/estado/indice") return INDICE
  if (url.pathname === "/api/mapa/municipios") return MAPA
  const seccion = /^\/api\/estado\/secciones\/([^/]+)$/.exec(url.pathname)
  return seccion ? (SECCIONES[seccion[1] ?? ""] ?? null) : null
}
