/**
 * UI-09 «Encuestas» (E8, sesión 7; guía de diseño, 10 nov): cuatro pestañas dentro del armazón — Tendencia,
 * Encuestas (registro con ficha), Captura y Posibles encuestas. Las encuestas son de terceros: VETA las registra
 * y las analiza, no hace encuestas propias ni las presenta como suyas (R10). No depende de la campaña activa.
 */
import { Tabs } from "radix-ui"
import { useState } from "react"

import type { crearCliente } from "../api/cliente"
import { formatearFecha } from "../territorial/formato"
import { type Ficha, nombreDe, useFichas, useOpciones, usePosibles, useTendencia } from "./datos"
import { type Inicio, PanelCaptura } from "./PanelCaptura"
import { Posibles } from "./Posibles"
import { Registro } from "./Registro"
import { Tendencia } from "./Tendencia"
import "../discurso/discurso.css"
import "../hallazgos/hallazgos.css"
import "../territorial/territorial.css"
import "./encuestas.css"

type Api = ReturnType<typeof crearCliente>
type Pestana = "tendencia" | "encuestas" | "captura" | "posibles"

export function Encuestas({ api }: { api: Api }) {
  const [pestana, setPestana] = useState<Pestana>("tendencia")
  const [vuelta, setVuelta] = useState(0)
  const [panel, setPanel] = useState<Inicio | null>(null)
  const [aviso, setAviso] = useState<string | null>(null)
  const fichas = useFichas(api, vuelta)
  const tendencia = useTendencia(api, vuelta)
  const opciones = useOpciones(api)
  const pendientes = usePosibles(api, "pendiente", vuelta)
  const ops = opciones.estado === "listo" ? opciones.datos : null
  const cambio = () => setVuelta((v) => v + 1)
  const listas = fichas.estado === "listo" ? fichas.datos : []
  const capturadas = listas.filter((f) => f.origen === "veta")

  const estado = (l: { estado: string }, que: string) =>
    l.estado === "error" ? (
      <p className="aviso aviso-critico">No se pudo leer {que}.</p>
    ) : (
      <p className="texto-2" role="status">
        Leyendo {que}…
      </p>
    )

  return (
    <section className="enc" aria-label="Encuestas">
      {aviso && (
        <p className="aviso aviso-ambar enc-aviso" role="status">
          <span aria-hidden="true">●</span> {aviso}
        </p>
      )}
      <Tabs.Root value={pestana} onValueChange={(v) => setPestana(v as Pestana)}>
        <Tabs.List className="terr-pestanas enc-pestanas enct-pestanas" aria-label="Secciones de encuestas">
          <Tabs.Trigger value="tendencia">Tendencia</Tabs.Trigger>
          <Tabs.Trigger value="encuestas">Encuestas{fichas.estado === "listo" ? ` (${listas.length})` : ""}</Tabs.Trigger>
          <Tabs.Trigger value="captura">Captura</Tabs.Trigger>
          <Tabs.Trigger value="posibles">Posibles encuestas{pendientes.estado === "listo" ? ` (${pendientes.datos.length})` : ""}</Tabs.Trigger>
        </Tabs.List>
        <Tabs.Content value="tendencia" className="enc-contenido">
          {tendencia.estado === "listo" && fichas.estado === "listo" ? (
            <Tendencia tendencia={tendencia.datos} fichas={fichas.datos} opciones={ops} />
          ) : (
            estado(tendencia.estado === "error" ? tendencia : fichas, "la tendencia")
          )}
        </Tabs.Content>
        <Tabs.Content value="encuestas" className="enc-contenido">
          {fichas.estado === "listo" ? (
            <Registro api={api} fichas={fichas.datos} opciones={ops} corregir={(f: Ficha) => setPanel({ ficha: f })} cambio={cambio} />
          ) : (
            estado(fichas, "las encuestas")
          )}
        </Tabs.Content>
        <Tabs.Content value="captura" className="enc-contenido">
          <div className="enc-bloque">
            <h2>Capturar una encuesta</h2>
            <p className="texto-2">
              Con su ficha técnica (casa, cliente, fechas, muestra, método, margen y registro) y sus resultados por escenario. Los números
              se pueden proponer desde la nota, el estudio en PDF o una imagen; tú los revisas.
            </p>
            <button type="button" className="dis-boton" disabled={!ops} onClick={() => setPanel({})}>
              Capturar una encuesta
            </button>
          </div>
          <div className="enc-bloque">
            <h2>Capturadas en VETA ({capturadas.length})</h2>
            {capturadas.length === 0 ? (
              <p className="texto-2">Ninguna todavía. Las del paquete del discurso se anotan desde «Encuestas».</p>
            ) : (
              <ul className="enc-capturadas">
                {capturadas.map((f) => (
                  <li key={f.encuesta_id}>
                    <span>
                      {nombreDe(ops?.casas, f.casa)} · {formatearFecha(f.fecha_serie)} · {f.resultados.length} resultados
                    </span>
                    <button type="button" className="dis-boton dis-boton-suave" onClick={() => setPanel({ ficha: f })}>
                      Corregir
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Tabs.Content>
        <Tabs.Content value="posibles" className="enc-contenido">
          <Posibles api={api} opciones={ops} vuelta={vuelta} cambio={cambio} capturar={setPanel} />
        </Tabs.Content>
      </Tabs.Root>
      {panel && ops && (
        <PanelCaptura
          api={api}
          opciones={ops}
          inicio={panel}
          cerrar={() => setPanel(null)}
          guardado={(clave, avisos) => {
            setPanel(null)
            setAviso(avisos.length ? `Se guardó ${clave} con avisos: ${avisos.join(" ")}` : `Se guardó ${clave}.`)
            cambio()
          }}
        />
      )}
      <p className="pantalla-nota">Encuestas publicadas por terceros: su ficha, su tendencia por escenario y su captura. VETA no hace encuestas propias (R10).</p>
    </section>
  )
}
