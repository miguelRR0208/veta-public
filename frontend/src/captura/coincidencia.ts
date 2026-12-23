/**
 * Coincidencia de una cita directa con su fragmento, mientras se escribe (E10, sesión 2). Es el mismo cálculo
 * que `veta.entorno.dominio.fragmentos.cobertura_de_cita`: fracción de las palabras de la cita (sin acentos,
 * signos ni mayúsculas) que están en el fragmento. Solo orienta: la que vale es la que calcula el servidor al
 * guardar (RT-18: por debajo del umbral se guarda «por verificar»).
 */

export function normalizar(texto: string): string {
  return (texto ?? "")
    .toLowerCase()
    .normalize("NFKD")
    .replace(/\p{M}/gu, "")
    .replace(/[^\p{L}\p{N}_]+/gu, " ")
    .trim()
}

export function coberturaDeCita(cita: string, fragmento: string): number {
  const palabras = normalizar(cita).split(" ").filter(Boolean)
  if (palabras.length === 0) return 0
  const fuente = new Set(normalizar(fragmento).split(" ").filter(Boolean))
  return palabras.filter((p) => fuente.has(p)).length / palabras.length
}

/** Porcentaje entero para mostrar («96 %»), redondeado como el servidor (tres decimales). */
export function porcentaje(valor: number): number {
  return Math.round(Math.round(valor * 1000) / 10)
}
