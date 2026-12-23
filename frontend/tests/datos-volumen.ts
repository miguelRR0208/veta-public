/**
 * Datos sintéticos de `/api/entorno/volumen` (C-38) para vitest y Playwright: actores, temas, municipios y medios
 * ficticios. Ocho semanas (la última en curso), un pico de «Actor A» (el total no da picos) y un medio propio.
 */
const SEMANAS = ["2026-09-28", "2026-10-05", "2026-10-12", "2026-10-19", "2026-10-26", "2026-11-02", "2026-11-09", "2026-11-16"]

const serie = (clave: string, nombre: string, notas: number[], propias: number[] = [], pico = -1) => ({
  clave,
  nombre,
  notas: notas.reduce((a, b) => a + b, 0),
  medio_propio: propias.reduce((a, b) => a + b, 0),
  semanas: notas.map((n, i) => ({ notas: n, medio_propio: propias[i] ?? 0, pico: i === pico })),
})

const TEMAS = ["Agua", "Seguridad", "Empleo", "Campo", "Salud", "Educación", "Caminos", "Energía", "Vivienda", "Minería", "Migración", "Transporte"]

export const VOLUMEN = {
  aviso: "Conteo automático de notas, no es una encuesta",
  fuente: "Búsquedas automáticas de VETA en prensa (Google News y sitios con API de WordPress)",
  nota: "Las notas se cuentan por su fecha de publicación. Nadie las ha leído ni clasificado.",
  corte: "2026-11-15T18:00:00Z",
  desde: "2026-09-28",
  hasta: "2026-11-22",
  semanas: SEMANAS,
  en_curso: "2026-11-16",
  cobertura_desde: "2026-10-19",
  regla: { umbral: 2, semanas_previas: 2, minimo: 5 },
  total: serie("total", "Todas las notas", [0, 0, 0, 12, 10, 24, 20, 3], [0, 0, 0, 1, 1, 2, 2, 0]),
  por_actor: [
    serie("actor_a", "Actor A", [0, 0, 0, 5, 4, 11, 8, 1], [0, 0, 0, 1, 1, 2, 2, 0], 5),
    serie("actor_b", "Actor B", [0, 0, 0, 4, 3, 4, 5, 0]),
  ],
  por_tema: TEMAS.map((t, i) => serie(t.toLowerCase(), t, [0, 0, 0, 2, 2, 3, i === 0 ? 6 : 1, 0])),
  por_municipio: [
    serie("32010", "Municipio Uno", [0, 0, 0, 3, 2, 6, 4, 1]),
    serie("32056", "Municipio Dos", [0, 0, 0, 1, 2, 3, 3, 0]),
  ],
  medios: [
    { nombre: "Diario Uno", medio_propio: false, notas: 40 },
    { nombre: "Diario Dos", medio_propio: false, notas: 23 },
    { nombre: "Medio P", medio_propio: true, notas: 6 },
  ],
  picos: [
    { dimension: "actor", clave: "actor_a", nombre: "Actor A", semana: "2026-11-02", notas: 9, previos: [4, 3], promedio: 3.5 },
  ],
  tema_municipio: TEMAS.map((t, i) => ({
    tema: t.toLowerCase(),
    tema_nombre: t,
    cvegeo: i % 2 === 0 ? "32010" : "32056",
    municipio: i % 2 === 0 ? "Municipio Uno" : "Municipio Dos",
    notas: 14 - i,
    medio_propio: i === 0 ? 2 : 0,
  })),
  ultima_cerrada: { semana: "2026-11-09", fin: "2026-11-15", notas: 20, medio_propio: 2, tema: "agua", tema_nombre: "Agua", tema_notas: 6 },
  notas_en_curso: 3,
}
