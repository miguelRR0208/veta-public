/**
 * Muestrario sintético de «Mi estado» (E13, sesión 3): una tarjeta por cada tipo de gráfica, para las pruebas de
 * unidad y de extremo a extremo. Ninguna cifra es real ni corresponde a una fuente: son números inventados.
 */

import { MAPA } from "./datos-estado"

interface Muestra {
  clave: string
  tipo: string
  eje?: "categoria" | "periodo"
  color?: string
  unidad?: string
  ancho?: number
  alto_px?: number | null
  centro?: "mayor" | "total" | null
  maximo?: string | null
  categorias: string[]
  variantes: { periodo: string | null; series: { nombre: string; datos: (string | null)[] }[] }[]
}

const ANIOS = ["2021", "2022", "2023", "2024", "2025"]

export const MUESTRAS: Muestra[] = [
  {
    clave: "problemas",
    tipo: "barras_h",
    color: "concepto",
    ancho: 12,
    alto_px: 400,
    categorias: ["Inseguridad y delincuencia", "Corrupción", "Desempleo", "Pobreza", "Concepto sin color fijo"],
    variantes: [
      {
        periodo: "2025",
        series: [
          { nombre: "2023", datos: ["58", "51.1", "30.5", "27", "10"] },
          { nombre: "2025", datos: ["61.2", "48.4", "33", null, "12.5"] },
        ],
      },
      { periodo: "2023", series: [{ nombre: "2023", datos: ["58", "51.1", "30.5", "27", "10"] }] },
    ],
  },
  {
    clave: "unidades",
    tipo: "barras_h_apiladas",
    color: "ordinal",
    unidad: "unidades",
    ancho: 7,
    categorias: ["Institución A", "Institución B", "Institución C"],
    variantes: [
      {
        periodo: "2025",
        series: [
          { nombre: "Primer nivel", datos: ["120", "45", "30"] },
          { nombre: "Segundo nivel", datos: ["14", "9", "4"] },
          { nombre: "Tercer nivel", datos: ["2", null, "1"] },
        ],
      },
    ],
  },
  {
    clave: "alfabetismo",
    tipo: "barras",
    color: "tema",
    ancho: 5,
    categorias: ["15 a 29", "30 a 44", "45 a 59", "60 y más"],
    variantes: [{ periodo: "2025", series: [{ nombre: "2025", datos: ["0.9", "1.8", "4.2", "13.6"] }] }],
  },
  {
    clave: "ingresos",
    tipo: "apiladas",
    eje: "periodo",
    color: "categorias",
    unidad: "miles de mdp",
    ancho: 7,
    categorias: ANIOS,
    variantes: [
      {
        periodo: null,
        series: [
          { nombre: "Fuente A", datos: ["12", "13", "14.5", "15", "16.2"] },
          { nombre: "Fuente B", datos: ["8", "8.4", "9", "9.9", "10.1"] },
          { nombre: "Fuente C", datos: ["2", "2.1", null, "2.6", "3"] },
        ],
      },
    ],
  },
  {
    clave: "frecuencia",
    tipo: "apiladas_100",
    color: "ordinal",
    unidad: "miles",
    ancho: 5,
    categorias: ["Grupo A", "Grupo B", "Grupo C"],
    variantes: [
      {
        periodo: "2025",
        series: [
          { nombre: "Mucho", datos: ["40", "25", "10"] },
          { nombre: "Algo", datos: ["30", "25", "20"] },
          { nombre: "Poco", datos: ["20", "30", "30"] },
          { nombre: "Nada", datos: ["10", "20", "40"] },
        ],
      },
    ],
  },
  {
    clave: "servicios",
    tipo: "lineas",
    eje: "periodo",
    color: "categorias",
    unidad: "pts",
    ancho: 7,
    maximo: "10",
    categorias: ANIOS,
    variantes: [
      {
        periodo: null,
        series: [
          { nombre: "Servicio A", datos: ["6.1", "6.3", "6.2", "6.6", "6.9"] },
          { nombre: "Servicio B", datos: ["4.8", null, "5.1", "5", "5.4"] },
          { nombre: "Servicio C", datos: ["7.2", "7.1", "7.4", "7.3", "7.8"] },
        ],
      },
    ],
  },
  {
    clave: "carencia",
    tipo: "areas",
    eje: "periodo",
    color: "tema",
    ancho: 5,
    categorias: ANIOS,
    variantes: [{ periodo: null, series: [{ nombre: "Población de ejemplo", datos: ["18.2", "21", "24.4", "22.9", "20.1"] }] }],
  },
  {
    clave: "desocupacion",
    tipo: "multiples",
    eje: "periodo",
    color: "tema",
    ancho: 12,
    categorias: ANIOS,
    variantes: [
      {
        periodo: null,
        series: [
          { nombre: "Tasa A", datos: ["3.1", "2.9", "2.7", "2.8", "2.5"] },
          { nombre: "Tasa B", datos: ["61", "60.2", "59.8", "60.4", null] },
        ],
      },
    ],
  },
  {
    clave: "piramide",
    tipo: "piramide",
    color: "sexo",
    ancho: 7,
    alto_px: 400,
    categorias: ["0-14", "15-29", "30-44", "45-59", "60 y más"],
    variantes: [
      {
        periodo: "2025",
        series: [
          { nombre: "Hombres", datos: ["13.1", "12.4", "10.2", "7.9", "5.1"] },
          { nombre: "Mujeres", datos: ["12.7", "12.9", "11", "8.6", "6.1"] },
        ],
      },
    ],
  },
  {
    clave: "composicion",
    tipo: "dona",
    color: "categorias",
    unidad: "miles de mdp",
    ancho: 5,
    centro: "total",
    categorias: ["Parte A", "Parte B", "Parte C", "Parte sin dato"],
    variantes: [{ periodo: "2025", series: [{ nombre: "2025", datos: ["16.2", "10.1", "3", null] }] }],
  },
  {
    clave: "urbana",
    tipo: "dona",
    color: "ordinal",
    ancho: 5,
    centro: "mayor",
    categorias: ["Urbana", "Rural"],
    variantes: [{ periodo: "2020", series: [{ nombre: "2020", datos: ["62.5", "37.5"] }] }],
  },
  {
    clave: "confianza",
    tipo: "medidor",
    color: "tema",
    unidad: "pts",
    ancho: 7,
    alto_px: null,
    maximo: "10",
    categorias: ["Institución A", "Institución B", "Institución C"],
    variantes: [{ periodo: "2025", series: [{ nombre: "2025", datos: ["7.4", "5", null] }] }],
  },
  {
    clave: "percepcion",
    tipo: "cuadricula",
    color: "tema",
    ancho: 5,
    alto_px: null,
    categorias: ["Total"],
    variantes: [
      { periodo: "2025", series: [{ nombre: "2025", datos: ["67.4"] }] },
      { periodo: "2024", series: [{ nombre: "2024", datos: ["71"] }] },
    ],
  },
  {
    clave: "escuelas",
    tipo: "segmentos",
    color: "tema",
    unidad: "planteles",
    ancho: 12,
    alto_px: null,
    categorias: ["Sostenimiento A", "Sostenimiento B", "Sostenimiento C"],
    variantes: [{ periodo: "2025", series: [{ nombre: "2025", datos: ["300", "150", "50"] }] }],
  },
  {
    clave: "vacia",
    tipo: "barras_h",
    color: "tema",
    ancho: 12,
    categorias: ["Categoría A", "Categoría B"],
    variantes: [{ periodo: "2025", series: [{ nombre: "2025", datos: [null, null] }] }],
  },
]

const comun = (m: Muestra) => ({
  clave: m.clave,
  subtema: "educacion-st0",
  titulo: `Muestra ${m.clave}`,
  subtitulo: `Tipo ${m.tipo}, datos inventados`,
  tipo: m.tipo,
  eje: m.eje ?? "categoria",
  color: m.color ?? "tema",
  unidad: m.unidad ?? "%",
  ancho: m.ancho ?? 6,
  alto_px: m.alto_px === undefined ? 300 : m.alto_px,
  nivel: "estado",
  nota: null,
  motivo_sin_dato: null,
})

const ENTIDAD = { cvegeo: "32", nombre: "Estado Ejemplo", municipios: 3 }

export const INDICE_TIPOS = {
  entidad: ENTIDAD,
  indicador_poblacion: "I-001.POBTOT",
  poblacion: null,
  temas: [
    {
      clave: "educacion",
      titulo: "Muestrario",
      icono: "libro",
      ambito: "Datos inventados",
      titular: null,
      subtemas: [
        {
          clave: "educacion-st0",
          titulo: "Un tipo por tarjeta",
          descripcion: "Todas las gráficas de la pantalla",
          icono: "libro",
          tarjetas: MUESTRAS.map((m) => ({ ...comun(m), con_datos: true })),
        },
      ],
    },
  ],
}

export const SECCION_TIPOS = {
  clave: "educacion",
  titulo: "Muestrario",
  entidad: ENTIDAD,
  tarjetas: MUESTRAS.map((m) => ({
    ...comun(m),
    centro: m.centro ?? null,
    maximo: m.maximo ?? null,
    categorias: m.categorias,
    variantes: m.variantes.map((v) => ({ periodo: v.periodo, series: v.series.map((s) => ({ ...s, dato_ids: s.datos.map(() => null) })) })),
    marcas: [],
    notas_de_serie: [],
    fuentes: ["FUENTE-A"],
    fecha_corte: "2025-10-15",
  })),
}

/** Lo que respondería la API con el muestrario; `null` si la dirección no es suya (404). */
export function responderTipos(url: URL): unknown {
  if (url.pathname === "/api/estado/indice") return INDICE_TIPOS
  if (url.pathname === "/api/estado/secciones/educacion") return SECCION_TIPOS
  if (url.pathname === "/api/mapa/municipios") return MAPA
  return null
}
