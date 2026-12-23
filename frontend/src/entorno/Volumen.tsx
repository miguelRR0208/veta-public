/**
 * Pestaña «Volumen» de UI-08 (C-38) y el rótulo común del conteo automático de notas. Tablas, no gráficas (la
 * pantalla no usa ECharts): notas por semana según la búsqueda que las encontró (actor, tema o municipio), picos
 * (ADR-019) y medios que más cubren. Cada cifra lleva su absoluto y el medio propio aparte (R8); el pico se dice
 * con texto y símbolo, no solo con color. Conteo automático, nunca encuesta (R10, R11).
 */
import { useState } from "react"

import { MedioPropio } from "../discurso/Piezas"
import { formatearFecha } from "../territorial/formato"
import { type SerieVolumen, textoNotas, textoPico, textoRotulo, type Volumen } from "./notas"

const INICIALES = 10

/** Rótulo obligatorio (R10, R11): «Conteo automático de notas, no es una encuesta», con fuente y corte. */
export function RotuloVolumen({ v }: { v: Volumen }) {
  return (
    <p className="aviso vol-rotulo" role="note">
      <span aria-hidden="true">ⓘ</span> {textoRotulo(v)}
    </p>
  )
}

type Dimension = "actor" | "tema" | "municipio"
const DIMENSIONES: { clave: Dimension; texto: string; columna: string }[] = [
  { clave: "actor", texto: "Por actor", columna: "Actor de la búsqueda" },
  { clave: "tema", texto: "Por tema", columna: "Tema de la búsqueda" },
  { clave: "municipio", texto: "Por municipio", columna: "Municipio de la búsqueda" },
]

function Fila({ s }: { s: SerieVolumen }) {
  return (
    <tr>
      <th scope="row">{s.nombre}</th>
      {s.semanas.map((c, i) => (
        <td key={i}>
          {c.notas}
          {c.medio_propio > 0 && <span className="enc-sub">{c.medio_propio} de medio propio</span>}
          {c.pico && (
            <span className="dis-insignia conv-alerta vol-pico">
              <span aria-hidden="true">▲</span> Pico
            </span>
          )}
        </td>
      ))}
      <td>
        {s.notas}
        {s.medio_propio > 0 && <span className="enc-sub">{s.medio_propio} de medio propio</span>}
      </td>
    </tr>
  )
}

export function PestanaVolumen({ v }: { v: Volumen }) {
  const [dimension, setDimension] = useState<Dimension>("actor")
  const [todas, setTodas] = useState(false)
  const [todosLosMedios, setTodosLosMedios] = useState(false)
  const elegida = DIMENSIONES.find((d) => d.clave === dimension)
  const series = { actor: v.por_actor, tema: v.por_tema, municipio: v.por_municipio }[dimension]
  const visibles = todas ? series : series.slice(0, INICIALES)
  const medios = todosLosMedios ? v.medios : v.medios.slice(0, INICIALES)
  return (
    <div className="conv">
      <RotuloVolumen v={v} />
      <p className="enc-sub">{v.nota}</p>
      <p>
        <strong>{textoNotas(v.total.notas, v.total.medio_propio)}</strong> publicadas del {formatearFecha(v.desde)} al {formatearFecha(v.hasta)} (
        {v.semanas.length} semanas de lunes a domingo; la última está en curso). El periodo elegido arriba no aplica aquí.
      </p>

      <section className="enc-tarjeta conv-bloque vol-bloque" aria-labelledby="vol-picos">
        <h2 id="vol-picos">Picos de volumen ({v.picos.length})</h2>
        <p className="enc-sub">
          Regla: una semana cerrada es pico cuando sus notas independientes (sin medio propio) llegan a {v.regla.umbral} veces el promedio de las{" "}
          {v.regla.semanas_previas} semanas anteriores y son al menos {v.regla.minimo}.{" "}
          {v.cobertura_desde
            ? `Solo se compara contra semanas ya recolectadas (desde la del ${formatearFecha(v.cobertura_desde)}), y cada actor, tema o municipio desde su primera semana con ${v.regla.minimo} notas o más: cuando una búsqueda empieza a correr, el salto no es un pico. El total no da picos, porque sube al agregar búsquedas.`
            : "Todavía no hay semanas recolectadas suficientes para comparar."}
        </p>
        {v.picos.length === 0 ? (
          <p className="texto-2">Ningún pico en las semanas mostradas.</p>
        ) : (
          <ul className="conv-citas">
            {v.picos.map((p) => (
              <li key={`${p.dimension}-${p.clave}-${p.semana}`} className="conv-cita">
                <span className="dis-insignia conv-alerta">
                  <span aria-hidden="true">▲</span> Pico
                </span>{" "}
                {textoPico(p)}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="enc-tarjeta conv-bloque vol-bloque" aria-labelledby="vol-semanas">
        <h2 id="vol-semanas">Notas por semana</h2>
        <div className="conv-vistas vol-vistas" role="group" aria-label="Contar las notas">
          {DIMENSIONES.map((d) => (
            <button
              key={d.clave}
              type="button"
              aria-pressed={d.clave === dimension}
              onClick={() => {
                setDimension(d.clave)
                setTodas(false)
              }}
            >
              {d.texto}
            </button>
          ))}
        </div>
        <p className="enc-sub">
          Una nota cuenta para {dimension === "actor" ? "el actor" : dimension === "tema" ? "el tema" : "el municipio"} de cada búsqueda que la
          encontró: puede contar en varias filas, y no prueba que la nota trate de eso.
          {dimension !== "actor" && " Solo entran las búsquedas por municipio y tema."}
        </p>
        <div className="enc-tabla-marco conv-matriz" tabIndex={0} role="region" aria-label="Notas por semana (se desplaza a lo ancho)">
          <table className="enc-tabla">
            <caption className="sr-only">Notas por semana, {elegida?.texto.toLocaleLowerCase("es")}, con el medio propio aparte</caption>
            <thead>
              <tr>
                <th scope="col">{elegida?.columna}</th>
                {v.semanas.map((s) => (
                  <th key={s} scope="col">
                    {formatearFecha(s)}
                    {s === v.en_curso && <span className="enc-sub">En curso</span>}
                  </th>
                ))}
                <th scope="col">Total</th>
              </tr>
            </thead>
            <tbody>
              <Fila s={v.total} />
              {visibles.map((s) => (
                <Fila key={s.clave} s={s} />
              ))}
            </tbody>
          </table>
        </div>
        {series.length === 0 && <p className="texto-2">Ninguna búsqueda de este tipo encontró notas en las semanas mostradas.</p>}
        {!todas && series.length > INICIALES && (
          <button type="button" className="conv-mas" onClick={() => setTodas(true)}>
            Mostrar los {series.length}
          </button>
        )}
      </section>

      <section className="enc-tarjeta conv-bloque vol-bloque" aria-labelledby="vol-medios">
        <h2 id="vol-medios">Medios que más cubren ({v.medios.length})</h2>
        <p className="enc-sub">Notas de cada medio en las semanas mostradas. El medio propio se marca y no cuenta como cobertura independiente.</p>
        {v.medios.length === 0 ? (
          <p className="texto-2">Sin notas en las semanas mostradas.</p>
        ) : (
          <div className="enc-tabla-marco" tabIndex={0} role="region" aria-label="Medios que más cubren (se desplaza a lo ancho)">
            <table className="enc-tabla">
              <caption className="sr-only">Notas por medio, de más a menos</caption>
              <thead>
                <tr>
                  <th scope="col">Medio</th>
                  <th scope="col">Notas</th>
                </tr>
              </thead>
              <tbody>
                {medios.map((m) => (
                  <tr key={`${m.nombre}-${m.medio_propio}`}>
                    <th scope="row">
                      {m.nombre} {m.medio_propio && <MedioPropio />}
                    </th>
                    <td>{m.notas}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {!todosLosMedios && v.medios.length > INICIALES && (
          <button type="button" className="conv-mas" onClick={() => setTodosLosMedios(true)}>
            Mostrar los {v.medios.length}
          </button>
        )}
      </section>
    </div>
  )
}
