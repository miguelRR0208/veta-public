/** Rótulos de UI-09 que no vienen en las opciones de la API. */

export const GRUPOS = [
  { clave: "candidato", nombre: "Preferencia por candidato" },
  { clave: "partido", nombre: "Preferencia por partido" },
  { clave: "opinion", nombre: "Opinión" },
] as const

export const NOMBRE_SALDO = "Saldo de opinión (buena − mala)"

export const ORIGEN_SALDO: Record<string, string> = {
  calculado: "Calculado (buena − mala)",
  publicado: "Publicado por la casa (no publicó el desglose)",
}

export const ORIGEN_PROPUESTA: Record<string, string> = {
  tabla: "Tabla del estudio",
  texto: "Texto",
  ocr: "OCR (imagen escaneada)",
  ia: "IA (por revisar)",
}

export const ESTADO_POSIBLE: Record<string, string> = {
  pendiente: "Pendiente",
  capturada: "Capturada",
  ya_registrada: "Ya registrada",
  descartada: "Descartada",
}
