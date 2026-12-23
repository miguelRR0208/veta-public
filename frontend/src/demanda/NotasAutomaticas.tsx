/**
 * Bloque «Notas por tema y municipio» de UI-14 (C-38): las notas que encontraron las búsquedas por municipio y
 * tema, sin que nadie las capture. No son señales de demanda (esas las marca una persona al leer): es un conteo
 * automático de notas, nunca una encuesta (R10, R11). Aquí el medio propio sí va aparte (R8, decisión de C-38), a
 * diferencia de los rankings de demanda (C-19). Ventana propia en semanas: no sigue el periodo de la pantalla.
 */
import { useState } from "react"

import type { crearCliente } from "../api/cliente"
import { formatearFecha } from "../discurso/Piezas"
import { RotuloVolumen } from "../entorno/Volumen"
import { textoNotas, useVolumen } from "../entorno/notas"

type Api = ReturnType<typeof crearCliente>
const INICIALES = 10

export function NotasAutomaticas({ api }: { api: Api }) {
  const [todas, setTodas] = useState(false)
  const lectura = useVolumen(api, true)
  const v = lectura?.estado === "listo" ? lectura.datos : null
  const filas = v ? (todas ? v.tema_municipio : v.tema_municipio.slice(0, INICIALES)) : []
  return (
    <section className="dem-bloque dem-notas" aria-labelledby="dem-notas">
      <h2 id="dem-notas">Notas por tema y municipio</h2>
      {lectura?.estado === "error" && <p className="aviso aviso-critico">No se pudo leer el conteo de notas.</p>}
      {lectura?.estado === "cargando" && (
        <p className="texto-2" role="status">
          Leyendo el conteo de notas…
        </p>
      )}
      {v && (
        <>
          <RotuloVolumen v={v} />
          <p className="dem-sub">
            Notas que encontraron las búsquedas por municipio y tema, publicadas del {formatearFecha(v.desde)} al {formatearFecha(v.hasta)} (últimas{" "}
            {v.semanas.length} semanas; no sigue el periodo de arriba). Todavía no son señales de demanda: nadie las ha leído, y que una búsqueda
            encuentre una nota no prueba que trate de ese tema en ese municipio.
          </p>
          {v.tema_municipio.length === 0 ? (
            <p className="dem-sin">Las búsquedas por municipio y tema no encontraron notas en esas semanas.</p>
          ) : (
            <div className="dem-tabla-marco" tabIndex={0} role="region" aria-label="Notas por tema y municipio (se desplaza a lo ancho)">
              <table className="dem-tabla">
                <caption className="sr-only">Notas por tema y municipio de la búsqueda, de más a menos</caption>
                <thead>
                  <tr>
                    <th scope="col">Tema</th>
                    <th scope="col">Municipio</th>
                    <th scope="col">Notas</th>
                  </tr>
                </thead>
                <tbody>
                  {filas.map((c) => (
                    <tr key={`${c.tema}|${c.cvegeo}`}>
                      <th scope="row">{c.tema_nombre}</th>
                      <td>{c.municipio}</td>
                      <td>{textoNotas(c.notas, c.medio_propio)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {!todas && v.tema_municipio.length > INICIALES && (
            <button type="button" className="dem-mas" onClick={() => setTodas(true)}>
              Mostrar las {v.tema_municipio.length} combinaciones
            </button>
          )}
        </>
      )}
    </section>
  )
}
