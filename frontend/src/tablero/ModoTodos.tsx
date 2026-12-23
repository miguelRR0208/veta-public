/**
 * Modo «Todos los municipios por indicador»: un indicador en los 58 municipios, en barras horizontales (de mayor
 * a menor o alfabético; una sola gráfica de ECharts) o en mosaico (un recuadro SVG por municipio con su
 * evolución, todos con la **misma escala** para que las alturas se comparen; decisión del 7 dic 2026). El
 * municipio a resaltar va en rojo; el estado, como línea punteada gris (salvo en los totales).
 */
import { lazy, Suspense, useMemo, useState } from "react"

import type { Lectura } from "../territorial/datos"
import { formatearFecha, formatearValor } from "../territorial/formato"
import { esTotal, type IndicadorPorMunicipios, numero, textoLugar } from "./datos"
import { escalaCompartida, MINI, opcionBarras58, trazoMini } from "./opciones"

const Grafica = lazy(() => import("./Grafica"))

interface Props {
  datos: Lectura<IndicadorPorMunicipios> | null
  resaltado: string
  resaltar: (cvegeo: string) => void
}

function Mosaico({ datos, resaltado, resaltar, orden }: { datos: IndicadorPorMunicipios; resaltado: string; resaltar: (c: string) => void; orden: string[] }) {
  const unidad = datos.indicador.unidad
  const conEstado = !esTotal(unidad)
  const series = useMemo(
    () => new Map(datos.municipios.map((m) => [m.cvegeo, (m.serie?.puntos ?? []).map((p) => numero(p.valor))])),
    [datos],
  )
  const periodos = datos.serie_estatal?.puntos.map((p) => p.periodo) ?? datos.municipios.find((m) => m.serie?.puntos.length)?.serie?.puntos.map((p) => p.periodo) ?? []
  const estatal = (datos.serie_estatal?.puntos ?? []).map((p) => numero(p.valor))
  const { minimo, maximo } = escalaCompartida([...series.values(), ...(conEstado ? [estatal] : [])])
  const trazoEstado = conEstado ? trazoMini(estatal, minimo, maximo) : ""
  const porCvegeo = new Map(datos.municipios.map((m) => [m.cvegeo, m]))
  return (
    <>
      <p className="tab-nota">
        Misma escala vertical en todos los recuadros{periodos.length ? `, de ${periodos[0]} a ${periodos.at(-1)}` : ""}. Toca un municipio para
        resaltarlo.
      </p>
      <div className="tab-mosaico">
        {orden.map((cvegeo) => {
          const m = porCvegeo.get(cvegeo)
          if (!m) return null
          const valores = series.get(cvegeo) ?? []
          const ultimo = valores.reduce<number>((u, v, i) => (v === null ? u : i), -1)
          const x = valores.length <= 1 ? MINI.ancho / 2 : MINI.margenX + (ultimo * (MINI.ancho - 2 * MINI.margenX)) / (valores.length - 1)
          const vUltimo = ultimo >= 0 ? valores[ultimo] : null
          const y = vUltimo === null || vUltimo === undefined ? null : MINI.alto - MINI.margenY - ((vUltimo - minimo) / (maximo - minimo || 1)) * (MINI.alto - 2 * MINI.margenY)
          const lugar = textoLugar(m.lugar_estatal, m.total_lugares)
          return (
            <button
              key={cvegeo}
              type="button"
              className="tab-tile"
              aria-pressed={cvegeo === resaltado}
              aria-label={`${m.nombre}: ${formatearValor(m.valor, unidad)}${lugar ? `, ${lugar}` : ""}. Pulsa para resaltarlo.`}
              onClick={() => resaltar(cvegeo)}
            >
              <span className="tab-tile-nm">{m.nombre}</span>
              <span className="tab-tile-vl">{formatearValor(m.valor, unidad)}</span>
              <span className="tab-tile-lg">{lugar ?? " "}</span>
              <svg viewBox={`0 0 ${MINI.ancho} ${MINI.alto}`} aria-hidden="true" focusable="false">
                {trazoEstado && <path className="tab-mini-e" d={trazoEstado} />}
                <path className="tab-mini-l" pathLength={1} d={trazoMini(valores, minimo, maximo)} />
                {y !== null && <circle cx={x.toFixed(1)} cy={y.toFixed(1)} r="3.4" />}
              </svg>
            </button>
          )
        })}
      </div>
    </>
  )
}

export function ModoTodos({ datos, resaltado, resaltar }: Props) {
  const [orden, setOrden] = useState<"desc" | "alfa">("desc")
  const [vistaElegida, setVista] = useState<"barras" | "mosaico">("barras")
  const [enTabla, setEnTabla] = useState(false)
  if (datos === null) return <p className="tab-nota">Elige un indicador en el panel.</p>
  if (datos.estado === "error") return <p className="aviso aviso-critico">No se pudo leer el indicador.</p>
  if (datos.estado === "cargando")
    return (
      <p className="tab-nota" role="status">
        Leyendo los 58 municipios…
      </p>
    )
  const d = datos.datos
  const unidad = d.indicador.unidad
  const total = esTotal(unidad)
  const estatal = total ? null : numero(d.valor_estatal)
  const conMosaico = d.municipios.some((m) => (m.serie?.puntos.length ?? 0) >= 2)
  const vista = conMosaico ? vistaElegida : "barras"
  const ordenados = [...d.municipios].sort((a, b) =>
    orden === "alfa"
      ? a.nombre.localeCompare(b.nombre, "es")
      : (numero(b.valor) ?? -Infinity) - (numero(a.valor) ?? -Infinity) || a.nombre.localeCompare(b.nombre, "es"),
  )
  const elegido = d.municipios.find((m) => m.cvegeo === resaltado)
  const lugarElegido = textoLugar(elegido?.lugar_estatal, elegido?.total_lugares)
  const conValor = ordenados.filter((m) => numero(m.valor) !== null)
  const alto = conValor[0]
  const bajo = conValor.at(-1)
  const texto = (v: string | null | undefined) => formatearValor(v, unidad)
  const descripcion = `Gráfica de barras horizontales: ${d.indicador.nombre} en los ${d.municipios.length} municipios, ${orden === "desc" ? "de mayor a menor" : "en orden alfabético"}.${alto && bajo ? ` El valor más alto es ${texto(alto.valor)} en ${alto.nombre} y el más bajo ${texto(bajo.valor)} en ${bajo.nombre}.` : ""}${elegido ? ` ${elegido.nombre}: ${texto(elegido.valor)}${lugarElegido ? `, ${lugarElegido}` : ""}.` : ""}${estatal !== null ? ` Zacatecas: ${texto(d.valor_estatal)}.` : ""} Use «Ver tabla» para los valores.`
  const barras = ordenados.map((m) => ({ nombre: m.nombre, valor: numero(m.valor), elegido: m.cvegeo === resaltado, lugar: textoLugar(m.lugar_estatal, m.total_lugares) }))

  return (
    <article className="tab-tarjeta tab-ancha" data-ambito={d.indicador.ambito} aria-label={d.indicador.nombre}>
      <div className="tab-b-cab">
        <div>
          <h3 className="tab-tt">{d.indicador.nombre}</h3>
          <p className="tab-sub">
            {d.indicador.tema_nombre} · periodo {d.periodo ?? "sin periodo"}
          </p>
        </div>
        {elegido && (
          <p className="tab-lectura">
            <span className="tab-v">{texto(elegido.valor)}</span>
            <span className="tab-u">
              {elegido.nombre}
              {lugarElegido ? `, ${lugarElegido}` : ""}
            </span>
          </p>
        )}
      </div>
      <div className="tab-barra">
        <div className="tab-seg tab-neutro" role="group" aria-label="Orden">
          <button type="button" aria-pressed={orden === "desc"} onClick={() => setOrden("desc")}>
            De mayor a menor
          </button>
          <button type="button" aria-pressed={orden === "alfa"} onClick={() => setOrden("alfa")}>
            Alfabético
          </button>
        </div>
        <div className="tab-seg tab-neutro" role="group" aria-label="Vista">
          <button type="button" aria-pressed={vista === "barras"} onClick={() => setVista("barras")}>
            Barras
          </button>
          <button type="button" aria-pressed={vista === "mosaico"} onClick={() => setVista("mosaico")} disabled={!conMosaico} title={conMosaico ? undefined : "Este indicador tiene un solo periodo con esta metodología"}>
            Mosaico
          </button>
        </div>
        <button type="button" className="tab-btn tab-der" aria-pressed={enTabla} onClick={() => setEnTabla((v) => !v)}>
          {enTabla ? "Ocultar tabla" : "Ver tabla"}
        </button>
      </div>
      <p className="tab-clave">
        <span>
          <i className="tab-s-sel" />
          {elegido?.nombre ?? "Municipio a resaltar"}
        </span>
        <span>
          <i className="tab-s-bar" />
          Los demás municipios
        </span>
        {estatal !== null && (
          <span>
            <i className="tab-s-ref" />
            Zacatecas: {texto(d.valor_estatal)}
          </span>
        )}
      </p>
      {!conMosaico && vistaElegida === "mosaico" && <p className="tab-nota">Este indicador tiene un solo periodo, por eso no hay mosaico de evolución.</p>}
      {vista === "barras" ? (
        <Suspense fallback={<div className="tab-lienzo" style={{ height: ordenados.length * 25 + 46 }} aria-hidden="true" />}>
          <Grafica
            className="tab-lienzo tab-lienzo-58"
            style={{ height: ordenados.length * 27 + 46 }}
            clave={`${d.indicador.clave}|${orden}|${resaltado}`}
            descripcion={descripcion}
            armar={(c, { ancho, animar }) => opcionBarras58(barras, { unidad, estatal }, c, ancho, animar)}
          />
        </Suspense>
      ) : (
        <Mosaico datos={d} resaltado={resaltado} resaltar={resaltar} orden={ordenados.map((m) => m.cvegeo)} />
      )}
      {enTabla && (
        <div className="tab-tabla" tabIndex={0}>
          <table>
            <caption>
              {d.indicador.nombre}. Los {d.municipios.length} municipios, {orden === "desc" ? "de mayor a menor" : "en orden alfabético"}.
            </caption>
            <thead>
              <tr>
                <th scope="col">Municipio</th>
                <th scope="col">{d.periodo ?? "Valor"}</th>
                <th scope="col">Lugar</th>
              </tr>
            </thead>
            <tbody>
              {ordenados.map((m) => (
                <tr key={m.cvegeo} data-elegido={m.cvegeo === resaltado ? "si" : "no"}>
                  <td>{m.nombre}</td>
                  <td>{texto(m.valor)}</td>
                  <td>{m.lugar_estatal ? `${m.lugar_estatal}.º` : "—"}</td>
                </tr>
              ))}
              {estatal !== null && (
                <tr>
                  <td>Zacatecas</td>
                  <td>{texto(d.valor_estatal)}</td>
                  <td>Estado</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
      <p className="tab-pie">
        <span>
          <b>Fuente:</b> {d.fuente ?? "sin fuente"}
        </span>
        <span>
          <b>Corte:</b> {formatearFecha(d.fecha_corte)}
        </span>
        {Object.values(d.marcas).length > 0 && <span>Marcas de calidad: {Object.values(d.marcas).join(", ")}</span>}
      </p>
    </article>
  )
}

