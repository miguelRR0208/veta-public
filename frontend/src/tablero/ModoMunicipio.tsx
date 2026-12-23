/**
 * Modo «Un municipio»: los ámbitos del municipio (franja oscura fija), la banda del ámbito y una tarjeta por
 * indicador elegido. Hasta pulsar «Ver gráficas» solo se ve qué se va a dibujar.
 *
 * Cada tarjeta muestra dónde queda el municipio entre los 58 con la **franja** de la ficha (SVG, decisión del
 * 8 dic 2026). Si el indicador tiene dos periodos o más con la misma metodología, también ofrece «Evolución»
 * (el municipio contra el estado), que es la vista por omisión. Si no, dice «Solo <periodo>» en lugar de un
 * botón desactivado. «Ver los 58» abre el modo «Todos los municipios» con ese indicador. Los colores se explican
 * en una sola leyenda arriba de las tarjetas, no dentro de cada gráfica.
 */
import { lazy, Suspense, useState } from "react"

import type { Esquemas } from "../api/cliente"
import type { Lectura } from "../territorial/datos"
import { GraficaFranja } from "../territorial/ficha/GraficaFranja"
import { formatearDiferencia, formatearFecha, formatearValor } from "../territorial/formato"
import { type AmbitoPanel, esTotal, numero, type SerieIndicador, textoLugar } from "./datos"
import { opcionEvolucion, type PuntoSerie } from "./opciones"
import { Vacio } from "./Piezas"

const Grafica = lazy(() => import("./Grafica"))

type Cifra = Esquemas["CifraSalida"]

interface Props {
  municipio: string
  ambitos: AmbitoPanel[]
  ambito: string | null
  elegirAmbito: (clave: string) => void
  cifras: Map<string, { cifra: Cifra; tema: string }>
  seleccion: string[]
  dibujados: string[] | null
  series: Lectura<SerieIndicador[]> | null
  ver: () => void
  puedeVer: boolean
  textoVer: string
  /** Abre «Todos los municipios» con este indicador y el municipio resaltado. */
  verLos58: (clave: string) => void
}

function puntosDe(serie: SerieIndicador | undefined): PuntoSerie[] {
  return (serie?.serie.puntos ?? []).map((p) => ({ periodo: p.periodo, valor: numero(p.valor), estatal: numero(p.valor_estatal) }))
}

function Relacion({ cifra }: { cifra: Cifra }) {
  const unidad = cifra.indicador.unidad
  const dif = numero(cifra.diferencia_estatal)
  const lugar = textoLugar(cifra.lugar_estatal, cifra.total_lugares)
  const total = esTotal(unidad)
  return (
    <p className="tab-cmp">
      {!total && dif !== null && (
        <span className="tab-rel">
          <span aria-hidden="true">{dif > 0 ? "▲" : dif < 0 ? "▼" : "="}</span>
          {dif > 0 ? "Más alto que el estado" : dif < 0 ? "Más bajo que el estado" : "Igual que el estado"}
          {dif !== 0 && <span className="tab-dif"> ({formatearDiferencia(cifra.diferencia_estatal, unidad)})</span>}
        </span>
      )}
      {lugar && <span className="tab-lugar">{lugar}, de mayor a menor</span>}
    </p>
  )
}

/** Qué significa cada marca de las gráficas; una sola vez, arriba de las tarjetas. */
function Leyenda({ municipio }: { municipio: string }) {
  return (
    <p className="tab-clave tab-clave-mun">
      <span>
        <i className="tab-s-sel" aria-hidden="true" />
        {municipio}
      </span>
      <span>
        <i className="tab-s-otro" aria-hidden="true" />
        Los demás municipios
      </span>
      <span>
        <i className="tab-s-ref" aria-hidden="true" />
        Zacatecas (estado; no se dibuja en los totales)
      </span>
    </p>
  )
}

function TarjetaIndicador({
  cifra,
  tema,
  serie,
  municipio,
  cargandoSerie,
  verLos58,
}: {
  cifra: Cifra
  tema: string
  serie: SerieIndicador | undefined
  municipio: string
  cargandoSerie: boolean
  verLos58: (clave: string) => void
}) {
  const { indicador } = cifra
  const unidad = indicador.unidad
  const puntos = puntosDe(serie)
  const conEvolucion = puntos.length >= 2
  const [eleccion, setEleccion] = useState<"evolucion" | "entre58" | null>(null)
  const vista = conEvolucion ? (eleccion ?? "evolucion") : "entre58"
  const [enTabla, setEnTabla] = useState(false)
  const total = esTotal(unidad)
  const valores = (cifra.distribucion ?? []).map(Number).filter(Number.isFinite)
  const estatal = total ? null : numero(cifra.valor_estatal)
  const texto = (v: number | null) => (v === null ? "sin dato" : formatearValor(String(v), unidad))

  const descripcion = `Gráfica de líneas: ${indicador.nombre} en ${municipio}, de ${texto(puntos[0]?.valor ?? null)} en ${puntos[0]?.periodo} a ${texto(puntos.at(-1)?.valor ?? null)} en ${puntos.at(-1)?.periodo}${total ? "" : ", con la línea de Zacatecas como referencia"}. Use «Ver tabla» para los valores.`

  return (
    <article className="tab-tarjeta" aria-label={indicador.nombre}>
      <h4>{indicador.nombre}</h4>
      <p className="tab-sub">
        {tema} · periodo {cifra.periodo}
      </p>
      <p className="tab-lectura">
        <span className="tab-v">{formatearValor(cifra.valor, unidad)}</span>
        <span className="tab-u">{municipio}</span>
      </p>
      <Relacion cifra={cifra} />
      <div className="tab-barra">
        {conEvolucion ? (
          <div className="tab-seg" role="group" aria-label="Vista de la gráfica">
            <button type="button" aria-pressed={vista === "evolucion"} onClick={() => setEleccion("evolucion")}>
              Evolución
            </button>
            <button type="button" aria-pressed={vista === "entre58"} onClick={() => setEleccion("entre58")}>
              Entre los 58
            </button>
          </div>
        ) : (
          <span className="tab-solo">{cargandoSerie ? "Leyendo la evolución…" : cifra.periodo ? `Solo ${cifra.periodo}` : "Un solo periodo"}</span>
        )}
        <div className="tab-acciones tab-der">
          <button type="button" className="tab-btn" onClick={() => verLos58(indicador.clave)}>
            Ver los 58 <span aria-hidden="true">→</span>
          </button>
          <button type="button" className="tab-btn" aria-pressed={enTabla} onClick={() => setEnTabla((v) => !v)}>
            {enTabla ? "Ver gráfica" : "Ver tabla"}
          </button>
        </div>
      </div>
      {enTabla ? (
        <div className="tab-tabla" tabIndex={0}>
          {vista === "evolucion" ? (
            <table>
              <caption>
                {indicador.nombre}. {municipio}
                {total ? "" : " y Zacatecas"}
              </caption>
              <thead>
                <tr>
                  <th scope="col">Periodo</th>
                  <th scope="col">{municipio}</th>
                  {!total && <th scope="col">Zacatecas</th>}
                </tr>
              </thead>
              <tbody>
                {puntos.map((p) => (
                  <tr key={p.periodo}>
                    <td>{p.periodo}</td>
                    <td>{formatearValor(p.valor === null ? null : String(p.valor), unidad)}</td>
                    {!total && <td>{formatearValor(p.estatal === null ? null : String(p.estatal), unidad)}</td>}
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <table>
              <caption>
                {indicador.nombre}, {cifra.periodo}
              </caption>
              <tbody>
                <tr>
                  <th scope="row">{municipio}</th>
                  <td>{formatearValor(cifra.valor, unidad)}</td>
                </tr>
                {estatal !== null && (
                  <tr>
                    <th scope="row">Zacatecas</th>
                    <td>{formatearValor(cifra.valor_estatal, unidad)}</td>
                  </tr>
                )}
                <tr>
                  <th scope="row">Lugar</th>
                  <td>{textoLugar(cifra.lugar_estatal, cifra.total_lugares) ?? "Sin dato"}</td>
                </tr>
                {valores.length > 0 && (
                  <tr>
                    <th scope="row">Valor más bajo y más alto</th>
                    <td>
                      {texto(Math.min(...valores))} a {texto(Math.max(...valores))}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          )}
        </div>
      ) : vista === "evolucion" ? (
        <Suspense fallback={<div className="tab-lienzo" aria-hidden="true" />}>
          <Grafica
            clave={`evo|${JSON.stringify(puntos)}|${total}`}
            descripcion={descripcion}
            armar={(c, { animar }) => opcionEvolucion(puntos, { nombre: municipio, unidad, conEstado: !total }, c, animar)}
          />
        </Suspense>
      ) : (
        <div className="tab-franja-caja">
          <GraficaFranja
            className="tab-franja"
            valores={cifra.distribucion ?? []}
            valor={cifra.valor}
            estatal={total ? null : cifra.valor_estatal}
            nombre={municipio}
            unidad={unidad}
          />
          {valores.length > 1 && (
            <p className="tab-franja-ejes" aria-hidden="true">
              <span>{texto(Math.min(...valores))}</span>
              <span>{texto(Math.max(...valores))}</span>
            </p>
          )}
        </div>
      )}
      <p className="tab-pie">
        <span>
          <b>Fuente:</b> {serie?.fuente ?? cifra.fuente ?? "sin fuente"}
        </span>
        <span>
          <b>Corte:</b> {formatearFecha(cifra.fecha_corte)}
        </span>
        {cifra.marcas.length > 0 && <span>{cifra.marcas.map((m) => m.nombre).join(" · ")}</span>}
      </p>
    </article>
  )
}

export function ModoMunicipio({ municipio, ambitos, ambito, elegirAmbito, cifras, seleccion, dibujados, series, ver, puedeVer, textoVer, verLos58 }: Props) {
  const actual = ambitos.find((a) => a.clave === ambito) ?? null
  const porClave = new Map((series?.estado === "listo" ? series.datos : []).map((s) => [s.indicador.clave, s]))
  return (
    <>
      <div className="tab-indice">
        <nav aria-label="Ámbitos">
          {ambitos.map((a) => (
            <button key={a.clave} type="button" data-ambito={a.clave} aria-pressed={a.clave === ambito} onClick={() => elegirAmbito(a.clave)}>
              <i aria-hidden="true" />
              {a.nombre}
            </button>
          ))}
        </nav>
      </div>
      {actual && (
        <div className="tab-banda" data-ambito={actual.clave}>
          <div>
            <h3>{actual.nombre}</h3>
            <p>
              {municipio}: {actual.temas.reduce((n, t) => n + t.indicadores.length, 0)} indicadores con dato en {actual.temas.length}{" "}
              {actual.temas.length === 1 ? "tema" : "temas"}.
            </p>
          </div>
        </div>
      )}
      {actual && dibujados === null ? (
        <Vacio titulo={`Aquí aparecerán las gráficas de ${actual.nombre}: ${municipio}`} ambitos={[actual]} seleccion={seleccion} ver={ver} puedeVer={puedeVer} textoVer={textoVer} />
      ) : (
        <>
          {series?.estado === "error" && <p className="aviso aviso-ambar">No se pudo leer la evolución; se muestran las cifras vigentes.</p>}
          {dibujados !== null && dibujados.length > 0 && !mismaLista(dibujados, seleccion) && (
            <p className="tab-nota" role="status">
              Cambiaste la selección: pulsa «{textoVer}» para dibujarla.
            </p>
          )}
          {dibujados !== null && dibujados.length > 0 && <Leyenda municipio={municipio} />}
          <div className="tab-fila" data-ambito={actual?.clave}>
            {(dibujados ?? []).map((clave) => {
              const dato = cifras.get(clave)
              if (!dato) return null
              return (
                <TarjetaIndicador
                  key={clave}
                  cifra={dato.cifra}
                  tema={dato.tema}
                  serie={porClave.get(clave)}
                  municipio={municipio}
                  cargandoSerie={series?.estado === "cargando"}
                  verLos58={verLos58}
                />
              )
            })}
          </div>
        </>
      )}
    </>
  )
}

const mismaLista = (a: readonly string[], b: readonly string[]) => a.length === b.length && a.every((x) => b.includes(x))
