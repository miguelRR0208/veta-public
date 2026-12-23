/**
 * Las tres gráficas de «Mi estado» que no usan ECharts: medidor de 0 al máximo, cuadrícula de 100 y barra
 * segmentada. Son HTML y CSS: toman el color de las variables del tema y cambian solas con el modo oscuro.
 * Un dato que falta se escribe «Sin dato» y no dibuja marca (nunca cero).
 */
import { SIN_DATO } from "../formato"
import type { DatosGrafica } from "./opciones"

const FORMATO = new Intl.NumberFormat("es-MX", { maximumFractionDigits: 1 })
const fmt = (n: number) => FORMATO.format(n)
const UN_DECIMAL = new Intl.NumberFormat("es-MX", { minimumFractionDigits: 1, maximumFractionDigits: 1 })

/** Una barra por categoría sobre una pista de 0 al máximo (10 si la tarjeta no dice otro). */
export function Medidor({ datos }: { datos: DatosGrafica }) {
  const maximo = datos.maximo ?? 10
  const valores = datos.series[0]?.datos ?? []
  return (
    <div className="est-medidor">
      <div className="est-medidor-cab" aria-hidden="true">
        <span />
        <div>
          <span>0</span>
          <span>{fmt(maximo / 2)}</span>
          <span>{fmt(maximo)}</span>
        </div>
        <span />
      </div>
      {datos.categorias.map((categoria, i) => {
        const valor = valores[i] ?? null
        const ancho = valor === null ? 0 : Math.max(0, Math.min(100, (valor / maximo) * 100))
        return (
          <div key={categoria} className="est-medidor-r">
            <span>{categoria}</span>
            <div
              className="est-pista"
              role="img"
              aria-label={valor === null ? `${categoria}: sin dato` : `${categoria}: ${fmt(valor)} de ${fmt(maximo)}`}
            >
              {valor !== null && <i style={{ width: `${ancho}%` }} />}
            </div>
            <span className="est-medidor-v">{valor === null ? "—" : UN_DECIMAL.format(valor)}</span>
          </div>
        )
      })}
    </div>
  )
}

/** Cien cuadros: se encienden tantos como el porcentaje, redondeado. Solo para cifras en %. */
export function Cuadricula({ datos, periodo }: { datos: DatosGrafica; periodo: string | null }) {
  const valor = datos.series[0]?.datos[0] ?? null
  if (valor === null) return <p className="est-sin-dato">{SIN_DATO}</p>
  const encendidos = Math.max(0, Math.min(100, Math.round(valor)))
  const nacional = datos.series[0]?.referencia?.[0] ?? null
  return (
    <div className="est-cuadricula-caja">
      <div className="est-cuadricula-v">
        {fmt(valor)}
        <small>de cada 100{periodo ? ` · ${periodo}` : ""}</small>
      </div>
      <div className="est-cuadricula" role="img" aria-label={`${encendidos} de cada 100`}>
        {Array.from({ length: 100 }, (_, i) => (
          <i key={i} className={i < encendidos ? "on" : undefined} />
        ))}
      </div>
      <p>Cada cuadro es 1 de cada 100.</p>
      {nacional !== null && <p className="est-ref-nacional">Nacional: {fmt(nacional)} de cada 100</p>}
    </div>
  )
}

/** Una tira dividida en proporción a cada parte, con su lista: valor y porcentaje del total. */
export function Segmentos({ datos }: { datos: DatosGrafica }) {
  const valores = datos.series[0]?.datos ?? []
  const partes = datos.categorias.map((nombre, i) => ({ nombre, valor: valores[i] ?? null, tono: `o${(i % 4) + 1}` }))
  const total = partes.reduce((suma, p) => suma + (p.valor ?? 0), 0)
  if (total <= 0) return <p className="est-sin-dato">{SIN_DATO}</p>
  return (
    <div className="est-segmentos">
      <div className="est-tira" role="img" aria-label={`Barra dividida en ${partes.length} partes; total ${fmt(total)} ${datos.unidad}`}>
        {partes.map((p) => p.valor !== null && p.valor > 0 && <i key={p.nombre} className={p.tono} style={{ flex: `${p.valor} 0 0` }} />)}
      </div>
      <ul>
        {partes.map((p) => (
          <li key={p.nombre}>
            <i className={p.tono} aria-hidden="true" />
            <span>{p.nombre}</span>
            <b>{p.valor === null ? SIN_DATO : fmt(p.valor)}</b>
            <span className="est-seg-p">{p.valor === null ? "" : `${fmt((p.valor / total) * 100)} %`}</span>
          </li>
        ))}
        <li className="est-seg-total">
          <i aria-hidden="true" />
          <span>Total</span>
          <b>{fmt(total)}</b>
          <span className="est-seg-p">100 %</span>
        </li>
      </ul>
    </div>
  )
}
