/**
 * Modo «Comparar municipios» (integra el comparador, UI-05): de 2 a 4 municipios, o uno contra el estado, en los
 * mismos indicadores y periodo (`/api/comparar`). Una tarjeta por indicador con una barra por territorio y su
 * letra (A a D, también en las barras, para no depender del color). Un dato estatal nunca se dibuja como
 * municipal (Q10). Dice «más alto» y «más bajo», nunca «mejor» o «peor».
 */
import { lazy, Suspense, useState } from "react"

import type { Lectura } from "../territorial/datos"
import { construirCsv, descargarCsv, etiquetaPresentacion, type Comparacion, type FilaComparada, nombreArchivoCsv } from "../territorial/comparar"
import { formatearFecha, formatearValor } from "../territorial/formato"
import { type AmbitoPanel, ENTIDAD, esTotal, LETRAS, numero } from "./datos"
import { opcionComparar, type TerritorioBarra } from "./opciones"
import { Etiqueta, Vacio } from "./Piezas"

const Grafica = lazy(() => import("./Grafica"))

/** Colores de A a D (paleta de gráficos, en orden) y el gris del estado. */
const COLOR_LETRA = ["var(--tab-c1)", "var(--tab-c2)", "var(--tab-c3)", "var(--tab-c4)"] as const

interface Props {
  territorios: { cvegeo: string; nombre: string }[]
  conEstado: boolean
  ambitos: AmbitoPanel[]
  seleccion: string[]
  dibujados: string[] | null
  comparacion: Lectura<Comparacion> | null
  ver: () => void
  puedeVer: boolean
  textoVer: string
}

interface Fila {
  letra: string
  cvegeo: string
  nombre: string
  esEstado: boolean
  valor: number | null
  presentacion: string
  color: string
}

function filasDe(fila: FilaComparada, territorios: { cvegeo: string; nombre: string }[]): Fila[] {
  const porCvegeo = new Map(fila.valores.map((v) => [v.territorio, v]))
  return territorios.map((t, i) => {
    const v = porCvegeo.get(t.cvegeo)
    const esEstado = t.cvegeo === ENTIDAD
    // Q10: en un municipio solo cuenta el dato municipal; el estado se compara como territorio.
    const valor = v && (esEstado || v.presentacion === "municipal") ? numero(v.valor) : null
    return {
      letra: esEstado ? "Estado" : (LETRAS[i] ?? "?"),
      cvegeo: t.cvegeo,
      nombre: t.nombre,
      esEstado,
      valor,
      presentacion: v?.presentacion ?? "sin_dato",
      color: esEstado ? "var(--tab-ref)" : (COLOR_LETRA[i] ?? "var(--tab-ref)"),
    }
  })
}

function TarjetaComparar({ fila, territorios, tema }: { fila: FilaComparada; territorios: { cvegeo: string; nombre: string }[]; tema: string }) {
  const [enTabla, setEnTabla] = useState(false)
  const unidad = fila.unidad ?? ""
  const total = esTotal(unidad)
  // Un total municipal contra el total del estado no dice nada: el estado se omite en ese indicador.
  const filas = filasDe(fila, territorios).filter((f) => !(f.esEstado && total))
  const municipios = filas.filter((f) => !f.esEstado && f.valor !== null)
  const max = Math.max(...municipios.map((f) => f.valor ?? -Infinity))
  const min = Math.min(...municipios.map((f) => f.valor ?? Infinity))
  const estado = filas.find((f) => f.esEstado)
  const unoContraEstado = municipios.length === 1 && estado !== undefined && estado.valor !== null
  const texto = (v: number | null) => (v === null ? "Sin dato" : formatearValor(String(v), unidad))

  const etiqueta = (f: Fila) => {
    if (f.esEstado || f.valor === null) return null
    if (unoContraEstado && estado?.valor !== null && estado?.valor !== undefined && f.valor !== estado.valor)
      return <Etiqueta sube={f.valor > estado.valor} texto={f.valor > estado.valor ? "Más alto que el estado" : "Más bajo que el estado"} />
    if (municipios.length >= 2 && max !== min) {
      if (f.valor === max) return <Etiqueta sube texto="Más alto de los elegidos" />
      if (f.valor === min) return <Etiqueta sube={false} texto="Más bajo de los elegidos" />
    }
    return null
  }

  const barras: TerritorioBarra[] = filas.map((f) => ({ letra: f.letra, nombre: f.nombre, valor: f.valor, color: f.color }))
  const descripcion = `Gráfica de barras: ${fila.nombre}${fila.periodo ? `, ${fila.periodo}` : ""}. ${filas.map((f) => `${f.letra}, ${f.nombre}: ${texto(f.valor)}`).join("; ")}. Use «Ver tabla» para los valores.`

  return (
    <article className="tab-tarjeta" aria-label={fila.nombre}>
      <h4>{fila.nombre}</h4>
      <p className="tab-sub">
        {tema}
        {fila.periodo ? ` · periodo ${fila.periodo}` : ""}
      </p>
      {enTabla ? (
        <div className="tab-tabla" tabIndex={0}>
          <table>
            <caption>{fila.nombre}</caption>
            <thead>
              <tr>
                <th scope="col">Territorio</th>
                <th scope="col">Valor</th>
                <th scope="col">Dato</th>
              </tr>
            </thead>
            <tbody>
              {filas.map((f) => (
                <tr key={f.cvegeo}>
                  <td>
                    {f.letra}. {f.nombre}
                  </td>
                  <td>{texto(f.valor)}</td>
                  <td>{f.esEstado ? "Dato estatal" : etiquetaPresentacion(f.presentacion)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Suspense fallback={<div className="tab-lienzo tab-lienzo-cmp" aria-hidden="true" />}>
          <Grafica
            className="tab-lienzo tab-lienzo-cmp"
            clave={JSON.stringify(barras)}
            descripcion={descripcion}
            armar={(c, { animar }) =>
              opcionComparar(
                barras.map((b, i) => ({ ...b, color: [c.c1, c.c2, c.c3, c.c4][filas[i]?.esEstado ? -1 : i] ?? c.ref })),
                unidad,
                c,
                animar,
              )
            }
          />
        </Suspense>
      )}
      <ul className="tab-terr">
        {filas.map((f) => (
          <li key={f.cvegeo}>
            <span className="tab-let" data-estado={f.esEstado ? "si" : "no"} style={{ borderColor: f.color }}>
              {f.esEstado ? "E" : f.letra}
            </span>
            <span className="tab-nm">{f.nombre}</span>
            <span className="tab-vl">{f.valor === null && !f.esEstado ? etiquetaPresentacion(f.presentacion) : texto(f.valor)}</span>
            {etiqueta(f)}
          </li>
        ))}
      </ul>
      {total && territorios.some((t) => t.cvegeo === ENTIDAD) && (
        <p className="tab-nota">Es un total: no se compara con el total del estado, por eso no se muestra.</p>
      )}
      <div className="tab-barra">
        <button type="button" className="tab-btn tab-der" aria-pressed={enTabla} onClick={() => setEnTabla((v) => !v)}>
          {enTabla ? "Ver gráfica" : "Ver tabla"}
        </button>
      </div>
      <p className="tab-pie">
        <span>
          <b>Fuente:</b> {fila.fuente ?? "sin fuente"}
        </span>
        <span>
          <b>Corte:</b> {formatearFecha(fila.valores.find((v) => v.fecha_corte)?.fecha_corte ?? null)}
        </span>
      </p>
    </article>
  )
}

export function ModoComparar({ territorios, conEstado, ambitos, seleccion, dibujados, comparacion, ver, puedeVer, textoVer }: Props) {
  const n = territorios.filter((t) => t.cvegeo !== ENTIDAD).length + (conEstado ? 1 : 0)
  const falta = n < 2
  const temaDe = new Map(ambitos.flatMap((a) => a.temas.flatMap((t) => t.indicadores.map((i) => [i.clave, `${a.nombre} · ${t.nombre}`] as const))))
  const filas = comparacion?.estado === "listo" ? comparacion.datos.filas : []
  const orden = new Map((dibujados ?? []).map((c, i) => [c, i]))
  return (
    <>
      <div className="tab-cab-c">
        <p>{falta ? "" : `Comparas ${n} territorios${dibujados ? `; ${dibujados.length} ${dibujados.length === 1 ? "indicador dibujado" : "indicadores dibujados"}` : ""}.`}</p>
        <button
          type="button"
          className="tab-btn"
          disabled={comparacion?.estado !== "listo"}
          onClick={() => comparacion?.estado === "listo" && descargarCsv(nombreArchivoCsv(), construirCsv(comparacion.datos))}
        >
          Exportar CSV
        </button>
      </div>
      {falta ? (
        <p className="aviso aviso-ambar" role="status">
          Elige al menos dos municipios, o un municipio y el estado.
        </p>
      ) : dibujados === null ? (
        <Vacio titulo="Aquí aparecerá la comparación" ambitos={ambitos} seleccion={seleccion} ver={ver} puedeVer={puedeVer} textoVer={textoVer} />
      ) : comparacion?.estado === "error" ? (
        <p className="aviso aviso-critico">No se pudo leer la comparación.</p>
      ) : comparacion?.estado !== "listo" ? (
        <p className="tab-nota" role="status">
          Leyendo la comparación…
        </p>
      ) : (
        <div className="tab-fila">
          {[...filas]
            .sort((a, b) => (orden.get(a.indicador) ?? 99) - (orden.get(b.indicador) ?? 99))
            .map((f) => (
              <TarjetaComparar key={f.indicador} fila={f} territorios={territorios} tema={temaDe.get(f.indicador) ?? ""} />
            ))}
        </div>
      )}
    </>
  )
}
