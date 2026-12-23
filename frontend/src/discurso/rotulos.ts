/**
 * Rótulos en español de los catálogos del discurso (los mismos de `catalogos/dominios.csv`). Lo que no se
 * conoce se muestra con su clave legible, nunca vacío.
 */

const FORMA: Record<string, string> = { cita_directa: "Cita directa", parafrasis: "Paráfrasis" }
const TIPO_AFIRMACION: Record<string, string> = {
  vision: "Visión",
  diagnostico: "Diagnóstico",
  propuesta: "Propuesta",
  compromiso: "Compromiso",
  ataque: "Ataque",
  defensa: "Defensa",
  alianza: "Alianza",
  dato_citado: "Dato citado",
  otro: "Otro",
}
const VERIFICACION: Record<string, string> = {
  verificado: "Verificado",
  por_verificar_audio: "Por verificar contra el audio",
  por_verificar_fuente: "Por verificar contra la fuente",
  contradicho: "Contradicho",
}
const TIPO_EVENTO: Record<string, string> = {
  gira: "Gira",
  mitin: "Mitin",
  entrevista: "Entrevista",
  reunion: "Reunión",
  evento_partido: "Evento de partido",
  acto_gobierno: "Acto de gobierno",
  acto_legislativo: "Acto legislativo",
}
const TIPO_DOCUMENTO: Record<string, string> = {
  prensa: "Prensa",
  video: "Video",
  legislativo: "Legislativo",
  encuesta: "Encuesta",
  otro: "Otro",
}
const EVIDENCIA: Record<string, string> = {
  afirmacion: "Afirmación",
  propuesta: "Propuesta",
  cifra_citada: "Cifra citada",
  encuesta: "Encuesta",
  encuesta_resultado: "Resultado de encuesta",
  trayectoria: "Trayectoria",
  evento: "Evento",
  senal_ciudadana: "Señal ciudadana",
  demanda_ciudadana: "Señal ciudadana",
  percepcion: "Percepción",
}
const TIPO_ACTOR: Record<string, string> = {
  contendiente: "Contendiente",
  referente: "Referente",
  partido_coalicion: "Partido o coalición",
  opcion: "Opción de encuesta",
}
const DATOS: Record<string, string> = {
  forma: "Forma",
  tipo: "Tipo",
  tema: "Tema",
  concrecion: "Concreción",
  hablante_confianza: "Confianza en el hablante",
  datos_citados: "Datos citados",
  valor: "Valor",
  valor_maximo: "Valor máximo",
  unidad: "Unidad",
  periodo_referido: "Periodo referido",
  fuente_que_cita: "Fuente que cita",
  fuente_oficial_comparable: "Fuente oficial comparable",
  valor_oficial: "Valor oficial",
  casa: "Casa encuestadora",
  cliente: "Cliente",
  levantamiento_inicio: "Inicio del levantamiento",
  levantamiento_fin: "Fin del levantamiento",
  muestra: "Muestra",
  metodo: "Método",
  margen_error: "Margen de error (puntos)",
  registrada_ante: "Registrada ante",
  metodologia_publica: "Metodología pública",
  escenario: "Escenario",
  metrica: "Métrica",
  autoria: "Autoría",
  resultado: "Resultado",
  sentido_voto: "Sentido del voto",
  fecha_es_publicacion: "La fecha es la de la nota",
  municipio: "Municipio",
  localidad: "Localidad",
  con_quien: "Con quién",
  tipo_senal: "Tipo de señal",
  formulada_por: "Quién la formula",
}
// E10: señales de demanda ciudadana (D-69 y D-70). Nunca nombres de personas (R5).
const TIPO_SENAL: Record<string, string> = {
  queja: "Queja",
  peticion: "Petición",
  problema_reportado: "Problema reportado",
}
const FORMULA_SENAL: Record<string, string> = {
  ciudadania: "Ciudadanía",
  organizacion: "Organización",
  autoridad: "Autoridad",
  medio: "El medio",
  no_se_sabe: "No se sabe",
}

export const legible = (clave: string): string => {
  const texto = clave.replaceAll("_", " ")
  return texto.charAt(0).toUpperCase() + texto.slice(1)
}
const de = (tabla: Record<string, string>) => (clave: string) => tabla[clave] ?? legible(clave)

export const rotuloForma = de(FORMA)
export const rotuloTipoAfirmacion = de(TIPO_AFIRMACION)
export const rotuloVerificacion = de(VERIFICACION)
export const rotuloTipoEvento = de(TIPO_EVENTO)
export const rotuloTipoDocumento = de(TIPO_DOCUMENTO)
export const rotuloEvidencia = de(EVIDENCIA)
export const rotuloTipoActor = de(TIPO_ACTOR)
export const rotuloDato = de(DATOS)
export const rotuloTipoSenal = de(TIPO_SENAL)
export const rotuloFormulaSenal = de(FORMULA_SENAL)

/** «sí/no» del paquete en palabras; el resto, tal cual (o la clave legible si es un catálogo conocido). */
export function valorDato(clave: string, valor: string | null): string {
  if (valor === null || valor === "") return "sin dato"
  if (valor === "si") return "Sí"
  if (valor === "no") return "No"
  if (clave === "forma") return rotuloForma(valor)
  if (clave === "tipo_senal") return rotuloTipoSenal(valor)
  if (clave === "formulada_por") return rotuloFormulaSenal(valor)
  if (clave === "tipo" && TIPO_AFIRMACION[valor]) return TIPO_AFIRMACION[valor]
  if (clave === "tipo" && TIPO_EVENTO[valor]) return TIPO_EVENTO[valor]
  return valor
}
