/**
 * Datos de las vistas de impresión: los arma el backend (`entregables.aplicacion.contenido`) y llegan
 * inyectados en `window.__VETA_IMPRESION__` (exportador) o por `POST /api/exportaciones/vista-previa`
 * (UI-12). Los números vienen como texto decimal exacto; la vista los formatea.
 */

export interface Encabezado {
  campana: string
  fecha: string
  fecha_texto: string
  marca: string
  destinatario: string
}

interface Comunes {
  titulo: string
  formato: string
  encabezado: Encabezado
  fuentes: string[]
  estimado: boolean
}

export interface HallazgoImpreso {
  hallazgo_id: string
  oracion: string
  tipo: string
  confianza: string
  caducidad: string
  marcas: string[]
  citas: string[]
  citas_mas: number
}

export interface ResumenMunicipal extends Comunes {
  tipo: "resumen_municipal"
  municipio: { cvegeo: string; nombre: string; cabecera: string | null }
  basicos: {
    poblacion: { indicador: string; valor: string | null; unidad: string; periodo: string } | null
    superficie_km2: string | null
    localidades: number | null
  }
  destacados: { indicador: string; regla: string; explicacion: string; marcas: string[] }[]
  destacados_mas: number
  citables: { tema: string; frase: string }[]
  citables_mas: number
  hallazgos: HallazgoImpreso[]
  hallazgos_mas: number
  electoral: {
    eleccion: string
    ganador: string | null
    porcentaje_ganador: string | null
    segmento: string | null
    porcentaje_campana: string | null
    estimado: boolean
    incompleto: boolean
  } | null
}

export interface HallazgosRevisados extends Comunes {
  tipo: "hallazgos"
  grupos: { tipo: string; nombre: string; hallazgos: HallazgoImpreso[] }[]
  total: number
}

export interface MunicipioDiagnostico {
  cvegeo: string
  nombre: string
  segmento: string | null
  indice: string | null
  componente: string | null
  cobertura: string | null
  estimado: boolean
  incompleto: boolean
}

export interface Diagnostico extends Comunes {
  tipo: "diagnostico"
  nota: string
  segmentos: Record<string, number>
  prioritarios: MunicipioDiagnostico[]
  municipios: MunicipioDiagnostico[]
  pesos: Record<string, string | null>
  total: number
}

export interface EscenarioImpreso extends Comunes {
  tipo: "escenarios"
  leyenda: string
  escenario: {
    nombre: string
    eleccion: string
    partidos: { clave: string; transferencia: string }[]
    reparto: string
    supuestos: string
  }
  marcador: { gana: number; no_gana: number; total: number }
  estado: { gana: boolean; margen_votos: string } | null
  municipios: { cvegeo: string; nombre: string; gana: boolean; margen_votos: string; estimado: boolean }[]
}

/** E9, sesión 4: conteos de la conversación, con el medio propio aparte (R8). */
export interface ConteoConversacion {
  afirmaciones: number
  documentos: number
  medio_propio: number
  independientes: number
}

/** Una cita con su liga al original (YouTube con t=, prensa con fragmento de texto). */
export interface CitaConversacion {
  clave: string
  actor: string
  tipo: string
  forma: string
  texto: string
  medio: string
  medio_propio: boolean
  fecha: string
  localizador: string
  enlace: string
  municipios: string[]
  verificacion: string
}

interface ConCitas {
  citas: CitaConversacion[]
  citas_mas: number
}

export interface PorBlancoImpreso {
  blanco: string
  afirmaciones: number
}

export interface ReporteSemanal extends Comunes {
  tipo: "reporte_semanal"
  semana: { inicio: string; fin: string }
  nota: string
  base: ConteoConversacion
  candidato:
    | (ConCitas & {
        actor: string
        dicen_de: ConteoConversacion
        por_actor: (ConteoConversacion & { actor: string })[]
        por_tipo: Record<string, number>
        dice: ConteoConversacion
      })
    | null
  alertas: {
    alcance: string
    dimension: string
    sujeto: string
    municipio: string | null
    inicio: string
    fin: string
    conteo: number
    previos: number[]
    promedio: string | null
    medio_propio: number
  }[]
  alertas_mas: number
  regla_alerta: { umbral: string | null; semanas_previas: number; minimo: number; semanas_municipio: number }
  hallazgos: HallazgoImpreso[]
  hallazgos_mas: number
  rivales: (ConCitas & {
    actor: string
    dice: ConteoConversacion
    temas: { tema: string; afirmaciones: number }[]
    ataques: PorBlancoImpreso[]
    defensas: PorBlancoImpreso[]
  })[]
  propuestas: {
    actor: string
    origen: "propuesta" | "por_consolidar"
    texto: string
    tema: string
    concrecion: string | null
    fecha: string
    enlace: string | null
  }[]
  propuestas_mas: number
  encuestas: {
    casa: string
    fecha_publicacion: string | null
    muestra: number | null
    margen: string | null
    registrada_ante: string
    medio: string | null
    medio_propio: boolean
    avisos: string[]
  }[]
}

export interface CeldaTema {
  afirmaciones: number
  medio_propio: number
  propuestas: number
  por_consolidar: number
  concrecion: string | null
}

export interface FichaRival extends Comunes, ConCitas {
  tipo: "ficha_rival"
  actor: string
  candidato: string | null
  periodo: { inicio: string; fin: string }
  nota: string
  comparabilidad: { comparable: boolean; texto: string }
  fuerza: {
    eleccion: string
    demarcacion: string
    postulado_por: string[]
    porcentaje: string | null
    primero: boolean
    estimado: boolean
  }[]
  dice: ConteoConversacion
  por_tipo: Record<string, number>
  ataques: PorBlancoImpreso[]
  defensas: PorBlancoImpreso[]
  encuadres: { subtema: string; afirmaciones: number; temas: string[] }[]
  giras: {
    total: number
    municipios: { municipio: string; visitas: number }[]
    municipios_mas: number
    con_fecha_de_publicacion: number
  }
  anuncios: { moneda: string; anuncios: number; con_gasto: number; minimo: string | null; maximo: string | null }[]
  propuestas: {
    total: number
    por_concrecion: Record<string, number>
    por_consolidar: number
    ejemplos: { texto: string; tema: string; concrecion: string }[]
    mas: number
  }
  temas: { tema: string; rival: CeldaTema | null; candidato: CeldaTema | null; etiquetas: string[] }[]
  hallazgos: HallazgoImpreso[]
  hallazgos_mas: number
}

/** E11, sesión 3 (RF-M2-03): informa, no sugiere agenda ni qué decir. */
export interface ResumenInformativo extends Comunes {
  tipo: "resumen_informativo"
  municipio: { cvegeo: string; nombre: string; cabecera: string | null }
  basicos: {
    poblacion: { indicador: string; valor: string | null; unidad: string; periodo: string; fuente: string | null } | null
    superficie_km2: string | null
    localidades: number | null
  }
  electoral: (ResumenMunicipal["electoral"] & { fuente?: string | null }) | null
  prioridad: { lugar: number | null; total: number; indice: string | null; cobertura: string | null; candidato: string | null } | null
  citables: { tema: string; frase: string; fuente: string; periodo: string }[]
  citables_mas: number
  sin_cifra: string[]
  discurso: {
    afirmaciones: number
    documentos: number
    medio_propio: number
    primera: string | null
    ultima: string | null
    actores: { actor: string; afirmaciones: number; medio_propio: number }[]
    actores_mas: number
    temas: { tema: string; afirmaciones: number }[]
    temas_mas: number
    citas: {
      actor: string
      texto: string
      forma: string
      tipo: string
      medio: string
      medio_propio: boolean
      fecha: string
      localizador: string
      enlace: string | null
    }[]
    citas_mas: number
  }
  demanda: {
    meses: number
    desde: string | null
    hasta: string
    documentos: number
    medio_propio: number
    temas: { tema: string; documentos: number; medio_propio: number }[]
    temas_mas: number
    nota: string
  }
  visitas: {
    actor: string | null
    total: number
    con_fecha_de_nota: number
    ultima: { fecha: string; fecha_es_publicacion: boolean; dias: number } | null
    recientes: { fecha: string; fecha_es_publicacion: boolean; tipo: string; medio: string | null; medio_propio: boolean; temas: string[] }[]
    recientes_mas: number
  }
}

export type DatosImpresion =
  | ResumenMunicipal
  | ResumenInformativo
  | HallazgosRevisados
  | Diagnostico
  | EscenarioImpreso
  | ReporteSemanal
  | FichaRival

export const NOMBRE_ENTREGABLE: Record<DatosImpresion["tipo"], string> = {
  resumen_municipal: "Resumen municipal",
  hallazgos: "Hallazgos revisados",
  diagnostico: "Diagnóstico territorial",
  escenarios: "Escenario de alianza",
  reporte_semanal: "Reporte semanal",
  ficha_rival: "Ficha de rival",
  resumen_informativo: "Resumen informativo",
}
