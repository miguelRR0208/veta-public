/**
 * Velo del estado seleccionado (C-02/C-03, 12 nov 2026): atenúa el mapa fuera de las entidades para que el estado
 * resalte frente al resto del país.
 */
type Anillo = number[][]
type Coleccion = { features: { geometry: unknown }[] }

/** Área con signo (fórmula del trapecio): el signo dice el sentido del anillo. */
function areaConSigno(anillo: Anillo): number {
  let suma = 0
  anillo.forEach(([x1 = 0, y1 = 0], i) => {
    const [x2 = x1, y2 = y1] = anillo[i + 1] ?? []
    suma += (x2 - x1) * (y2 + y1)
  })
  return suma
}

/**
 * Velo: un rectángulo del mundo con las entidades como huecos. MapLibre toma como hueco el anillo con sentido
 * contrario al exterior, así que cada hueco se orienta al revés que el rectángulo.
 */
export function veloFueraDe(entidades: Coleccion | null | undefined) {
  const exterior: Anillo = [[-180, -85], [180, -85], [180, 85], [-180, 85], [-180, -85]]
  const huecos: Anillo[] = []
  for (const f of entidades?.features ?? []) {
    const g = f.geometry as { type?: string; coordinates?: unknown }
    const poligonos = (g.type === "Polygon" ? [g.coordinates] : g.type === "MultiPolygon" ? g.coordinates : []) as Anillo[][]
    for (const poligono of poligonos) {
      const anillo = poligono[0]
      if (!anillo || anillo.length < 4) continue
      const mismoSentido = Math.sign(areaConSigno(anillo)) === Math.sign(areaConSigno(exterior))
      huecos.push(mismoSentido ? [...anillo].reverse() : anillo)
    }
  }
  return {
    type: "FeatureCollection" as const,
    features: [{ type: "Feature" as const, properties: {}, geometry: { type: "Polygon" as const, coordinates: [exterior, ...huecos] } }],
  }
}
