/**
 * Franja de los 58 municipios de una cifra, en SVG (RB-01): una línea, un punto gris por municipio, el elegido
 * resaltado y el valor estatal como línea punteada. Sin ECharts ni lienzo: la ficha monta una por cifra y el
 * buscador puede mostrar cientos a la vez. Es una imagen descrita en palabras para lectores de pantalla.
 */
import { useMemo } from "react"

import { type DatosFranja, geometriaFranja, GRAFITO, GRIS, RESALTADO } from "./franja"

const pct = (n: number) => `${n}%`

/** `className` permite otro tamaño fuera de la ficha (el tablero de Panorama la usa más alta). */
export function GraficaFranja({ valores, valor, estatal, nombre, unidad, className = "terr-franja-grafica" }: DatosFranja & { className?: string }) {
  // Los valores llegan como arreglo nuevo en cada render: se comparan por contenido.
  const serie = valores.join(",")
  const { puntos, propio, estatal: linea, descripcion } = useMemo(
    () => geometriaFranja({ valores: serie ? serie.split(",") : [], valor, estatal, nombre, unidad }),
    [serie, valor, estatal, nombre, unidad],
  )

  return (
    <svg className={className} role="img" aria-label={descripcion} focusable="false">
      <line x1="2%" x2="98%" y1="50%" y2="50%" stroke="#CBD5E1" strokeWidth="1" />
      {puntos.map((x, i) => (
        <circle key={i} cx={pct(x)} cy="50%" r="3.5" fill={GRIS} fillOpacity="0.45" />
      ))}
      {linea !== null && <line x1={pct(linea)} x2={pct(linea)} y1="12%" y2="88%" stroke={GRAFITO} strokeWidth="1" strokeDasharray="4 3" />}
      {propio !== null && <circle cx={pct(propio)} cy="50%" r="6.5" fill={RESALTADO} stroke="#FFFFFF" strokeWidth="2" />}
    </svg>
  )
}
