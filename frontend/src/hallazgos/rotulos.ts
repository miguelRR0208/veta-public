/**
 * Rótulos de la bandeja de hallazgos en texto llano (UI-10). Tipos de D-19 (los 16 del dominio,
 * `hallazgos.dominio.hallazgo.TIPOS`), orígenes de D-51 y motivos de caducidad. Una clave nueva que aún no
 * tenga rótulo se muestra tal cual, sin guiones bajos.
 *
 * Cada tipo lleva también su ayuda (C-39): qué dice la regla que lo produce, sin interpretar (R10, R11).
 */
const de =
  (mapa: Record<string, string>) =>
  (clave: string | null | undefined): string =>
    clave ? (mapa[clave] ?? clave.replaceAll("_", " ")) : ""

/** En el orden de la bandeja: datos, gira y demanda, discurso y, al final, los del paquete. */
const TIPOS: Record<string, { nombre: string; ayuda: string }> = {
  extremo_estatal: {
    nombre: "Extremo en el estado",
    ayuda:
      "El municipio está entre los primeros o los últimos lugares del estado en un indicador de la campaña. Describe el dato; no dice por qué ocurre.",
  },
  cambio_fuerte: {
    nombre: "Cambio fuerte",
    ayuda:
      "El indicador del municipio cambió entre dos periodos más que en casi todo el estado, con la misma metodología en ambos.",
  },
  cifra_titular: {
    nombre: "Cifra titular",
    ayuda: "Un dato citable del tema, ya revisado y vigente, que puede usarse como cifra principal.",
  },
  prioritario_sin_atencion: {
    nombre: "Prioritario sin atención",
    ayuda:
      "Un municipio de los primeros del índice de prioridad de la campaña no tiene visita publicada del candidato en el periodo de atención. Solo cuenta lo que publica la prensa: informa, no sugiere agenda.",
  },
  coincidencia_demanda: {
    nombre: "Coincidencia de demanda",
    ayuda:
      "En el municipio coinciden notas independientes que piden algo sobre un tema y un indicador de ese tema entre los más adversos del estado. Coinciden; una cosa no explica la otra. Es señal de quien publica, no una encuesta.",
  },
  dolor_sin_voz: {
    nombre: "Dolor sin voz",
    ayuda:
      "Un asunto de la demanda con varias fuentes y municipios que ninguna afirmación de los contendientes menciona (o solo una). Se busca por las palabras del asunto; si del tema general sí hablan, la oración lo dice. Señal de quien publica, no encuesta.",
  },
  dolor_persistente: {
    nombre: "Dolor persistente",
    ayuda: "Un asunto de la demanda que aparece en muchos de los últimos 12 meses. La recolección no es pareja entre meses: la base de cálculo dice cuántas señales hubo en cada uno.",
  },
  dolor_que_crece: {
    nombre: "Dolor que crece",
    ayuda: "Un asunto que pesa en las señales del último mes cerrado al menos el doble que en los meses anteriores. Se mide en proporción porque el volumen depende de cuánto se recolectó.",
  },
  discurso_contra_demanda: {
    nombre: "Discurso contra demanda",
    ayuda: "En un municipio que un contendiente nombra seguido, si el tema que más pide la gente está fuera de los tres de los que más habla él o es justo el primero.",
  },
  percepcion_por_emisor: {
    nombre: "Lo que se dice del actor",
    ayuda: "Juicios sobre un contendiente dichos por quien no es actor: cuántos son favorables, desfavorables o mixtos y quién los expresa. Describe quién publica, no lo que piensa la población.",
  },
  tema_vacio: {
    nombre: "Tema vacío",
    ayuda: "Al menos un contendiente habla del tema, pero ninguno tiene una propuesta registrada sobre él.",
  },
  tema_exclusivo: {
    nombre: "Tema exclusivo",
    ayuda: "Un solo contendiente habla del tema, con el mínimo de afirmaciones que fija la campaña.",
  },
  tema_disputado: {
    nombre: "Tema disputado",
    ayuda: "El candidato y al menos un rival tienen propuesta sobre el mismo tema. Si además el rival habla más del tema y el candidato llegó antes, la oración lo dice.",
  },
  le_disputan_su_tema: {
    nombre: "Le disputan su tema",
    ayuda: "En la ventana, un rival habla de un tema más que el candidato, que lo propuso antes (propuesta, afirmación o registro legislativo) o hablaba más de él antes. Mide volumen y tiempo, no el contenido.",
  },
  casas_no_coinciden: {
    nombre: "Casas que no coinciden",
    ayuda: "En la encuesta más reciente de cada casa dentro de la ventana, quién va primero en cada escenario (intención bruta). Solo cuenta si la ventaja sobre el segundo supera el margen publicado; sin margen no se puede medir y la lectura queda fuera.",
  },
  tendencia_misma_casa: {
    nombre: "Tendencia en la misma casa",
    ayuda: "La misma casa, el mismo escenario y la misma métrica en al menos tres entregas. Cuenta el cambio de la primera a la última si supera el mayor margen publicado; se muestran todos los valores para ver el camino. No es una prueba estadística.",
  },
  vacio_del_actor: {
    nombre: "Vacío del actor",
    ayuda: "Temas ligados a un ámbito de los que un contendiente no dijo nada en la ventana mientras los demás sí hablan. Solo si el actor tiene documentos suficientes: con pocos, el silencio puede ser un hueco de la recolección.",
  },
  contraste: {
    nombre: "Contraste",
    ayuda:
      "Una diferencia entre dos lados: propuestas del candidato y de un rival en un mismo tema (por lo concretas que son o porque una persona confirmó que difieren), o la intención de voto de un contendiente frente a la preferencia por quien lo postula en una misma encuesta, solo cuando supera el margen publicado.",
  },
  inconsistencia: {
    nombre: "Inconsistencia de cifras",
    ayuda:
      "Una cifra que citó un actor difiere del valor oficial o se contradice con otra que dio él mismo para el mismo periodo.",
  },
  cambio_de_cifra: {
    nombre: "La cifra cambió con el tiempo",
    ayuda:
      "Un actor dio cifras distintas del mismo indicador, pero para periodos distintos: no se contradice, la cifra cambió. Se muestran en orden, con el periodo que citó.",
  },
  ataque_nuevo: {
    nombre: "Ataque nuevo",
    ayuda:
      "Un contendiente ataca a alguien a quien no había atacado en los días anteriores: vuelve a atacarlo después de un tiempo o es el primer ataque que registran los datos. Dice qué pasó, no lo interpreta.",
  },
  ataque_intensificado: {
    nombre: "Ataque intensificado",
    ayuda:
      "En una semana, un contendiente atacó al mismo blanco al menos el mínimo de veces y el doble de su promedio de las semanas anteriores (los mismos parámetros que las alertas). Dice qué pasó, no lo interpreta.",
  },
  alerta: {
    nombre: "Alerta",
    ayuda:
      "En la semana cerrada, lo que publica un contendiente, lo que otros publican sobre él o lo que se publica de un tema llegó a varias veces su promedio anterior. Es señal de quien publica, no medición de opinión ni encuesta.",
  },
  oportunidad: {
    nombre: "Oportunidad",
    ayuda:
      "Interpretación que llegó con el paquete del discurso o que escribió una persona: algo que favorece al candidato. No la produce una regla.",
  },
  riesgo: {
    nombre: "Riesgo",
    ayuda:
      "Interpretación que llegó con el paquete del discurso o que escribió una persona: algo que puede perjudicar al candidato. No la produce una regla.",
  },
}

/** Orden de los grupos en la bandeja. */
export const ORDEN_TIPOS = Object.keys(TIPOS)
export const TIPOS_HALLAZGO = Object.entries(TIPOS).map(([clave, t]) => ({ clave, nombre: t.nombre }))

export const rotuloTipo = de(Object.fromEntries(Object.entries(TIPOS).map(([clave, t]) => [clave, t.nombre])))
/** Ayuda ⓘ del tipo; cadena vacía si la clave aún no está en el catálogo. */
export const ayudaTipo = (clave: string): string => TIPOS[clave]?.ayuda ?? ""
export const rotuloConfianza = de({ alta: "Confianza alta", media: "Confianza media", baja: "Confianza baja" })
export const rotuloOrigen = de({ regla: "Regla determinista", persona: "Corrección de una persona", importado: "Paquete del discurso" })
export const rotuloEstado = de({ borrador: "Borrador", revisado: "Revisado", descartado: "Descartado" })
export const rotuloMotivo = de({
  fecha: "venció su fecha",
  reemplazado: "lo reemplazó otro hallazgo",
  sin_sustento: "la regla ya no lo sostiene",
})

/**
 * Sujeto de un hallazgo, para su título corto (C-39): actores, temas y municipios, en ese orden. Hoy solo el
 * detalle los trae; el listado de la API no (por eso en la lista el título es el tipo y la clave). Los
 * municipios llegan como clave INEGI, sin nombre.
 */
export interface ConSujeto {
  tipo: string
  actores?: { nombre: string }[]
  temas?: { nombre: string }[]
  municipios?: string[]
}

export function sujetoHallazgo(h: ConSujeto): string[] {
  return [
    ...(h.actores ?? []).map((a) => a.nombre),
    ...(h.temas ?? []).map((t) => t.nombre),
    ...(h.municipios ?? []).map((m) => `municipio ${m}`),
  ]
}

/** Título corto: el tipo y su sujeto («Tema disputado: Actor A, Agua»). Sin sujeto, solo el tipo. */
export function tituloCorto(h: ConSujeto): string {
  const sujeto = sujetoHallazgo(h)
  return sujeto.length > 0 ? `${rotuloTipo(h.tipo)}: ${sujeto.join(", ")}` : rotuloTipo(h.tipo)
}

const llano = (texto: string) =>
  texto
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()

interface Buscable extends ConSujeto {
  hallazgo_id: string
  oracion: string
  confianza: string
}

/**
 * Filtro del buscador, del lado del cliente (C-39): cada palabra debe estar en la oración, la clave, el
 * rótulo del tipo, el de la confianza o el sujeto (si el hallazgo lo trae). Sin mayúsculas ni acentos.
 */
export function coincide(h: Buscable, texto: string, confianza: string): boolean {
  if (confianza !== "" && h.confianza !== confianza) return false
  const palabras = llano(texto).split(/\s+/).filter(Boolean)
  if (palabras.length === 0) return true
  const pajar = llano([h.oracion, h.hallazgo_id, rotuloTipo(h.tipo), rotuloConfianza(h.confianza), ...sujetoHallazgo(h)].join(" "))
  return palabras.every((p) => pajar.includes(p))
}
