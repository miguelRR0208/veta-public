/**
 * Pestaña «Posibles encuestas» de UI-09: notas en las que el detector vio una encuesta (término y casa conocida,
 * o término y varios porcentajes). Capturar abre el panel con la nota y sus propuestas; «Ya registrada» la liga
 * con la encuesta sugerida; descartar pide motivo en un cuadro propio (guía de diseño, 10 nov).
 */
import { AlertDialog } from "radix-ui"
import { useState } from "react"

import type { crearCliente } from "../api/cliente"
import { MedioPropio } from "../discurso/Piezas"
import { formatearFecha } from "../territorial/formato"
import { acciones, type EstadoPosible, nombreDe, type Opciones, type Posible, usePosibles } from "./datos"
import type { Inicio } from "./PanelCaptura"
import { ESTADO_POSIBLE } from "./rotulos"

type Api = ReturnType<typeof crearCliente>

interface Props {
  api: Api
  opciones: Opciones | null
  vuelta: number
  cambio: () => void
  capturar: (i: Inicio) => void
}

function Descartar({ alConfirmar }: { alConfirmar: (motivo: string) => void }) {
  const [abierto, setAbierto] = useState(false)
  const [motivo, setMotivo] = useState("")
  return (
    <AlertDialog.Root open={abierto} onOpenChange={setAbierto}>
      <AlertDialog.Trigger className="dis-boton dis-boton-suave">Descartar</AlertDialog.Trigger>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className="vis-fondo" />
        <AlertDialog.Content className="hal-confirmar">
          <AlertDialog.Title>¿Descartar esta nota?</AlertDialog.Title>
          <AlertDialog.Description className="texto-2">No es una encuesta que se registre. Se puede reabrir después.</AlertDialog.Description>
          <label className="enc-campo">
            Motivo
            <textarea rows={2} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
          </label>
          <div className="hal-acciones">
            <AlertDialog.Action className="dis-boton" disabled={motivo.trim() === ""} onClick={() => alConfirmar(motivo.trim())}>
              Descartar
            </AlertDialog.Action>
            <AlertDialog.Cancel className="dis-boton dis-boton-suave">Cancelar</AlertDialog.Cancel>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  )
}

function Nota({ p, opciones, resolver, capturar }: { p: Posible; opciones: Opciones | null } & Pick<Props, "capturar"> & {
  resolver: (accion: "descartar" | "ya_registrada" | "reabrir", extra?: { encuesta_id?: string; motivo?: string }) => void
}) {
  const [ligada, setLigada] = useState(p.misma_encuesta[0] ?? "")
  return (
    <li className="enc-posible">
      <p className="enc-posible-titulo">
        <a href={p.url} target="_blank" rel="noreferrer" className="enc-enlace">
          {p.titulo || p.doc_id}
        </a>
      </p>
      <p className="enc-insignias">
        {p.medio && <span className="dis-insignia">{p.medio}</span>}
        {p.medio_propio && <MedioPropio />}
        <span className="dis-insignia">{formatearFecha(p.fecha)}</span>
        {p.estado !== "pendiente" && <span className="dis-insignia">{ESTADO_POSIBLE[p.estado] ?? p.estado}</span>}
      </p>
      <p className="enc-sub">
        Casa sugerida: {p.casas.length ? p.casas.map((c) => nombreDe(opciones?.casas, c)).join(", ") : "ninguna conocida"} · {p.porcentajes}{" "}
        porcentajes · términos: {p.terminos.join(", ")}
      </p>
      {p.motivo_descarte && <p className="enc-sub">Motivo: {p.motivo_descarte}</p>}
      {p.encuesta_id && <p className="enc-sub">Encuesta: {p.encuesta_id}</p>}
      {p.estado === "pendiente" ? (
        <div className="hal-acciones">
          <button type="button" className="dis-boton" onClick={() => capturar({ docId: p.doc_id, posibleId: p.posible_id, casa: p.casas[0] })}>
            Capturar
          </button>
          {p.misma_encuesta.length > 0 && (
            <span className="enc-ya">
              <label className="sr-only" htmlFor={`ya-${p.posible_id}`}>
                Encuesta ya registrada
              </label>
              <select id={`ya-${p.posible_id}`} value={ligada} onChange={(e) => setLigada(e.target.value)}>
                {p.misma_encuesta.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
              <button type="button" className="dis-boton dis-boton-suave" onClick={() => resolver("ya_registrada", { encuesta_id: ligada })}>
                Ya registrada
              </button>
            </span>
          )}
          <Descartar alConfirmar={(motivo) => resolver("descartar", { motivo })} />
        </div>
      ) : (
        <button type="button" className="dis-boton dis-boton-suave" onClick={() => resolver("reabrir")}>
          Reabrir
        </button>
      )}
    </li>
  )
}

export function Posibles({ api, opciones, vuelta, cambio, capturar }: Props) {
  const [estado, setEstado] = useState<EstadoPosible>("pendiente")
  const [mensaje, setMensaje] = useState<string | null>(null)
  const lectura = usePosibles(api, estado, vuelta)
  const resolver = async (p: Posible, accion: "descartar" | "ya_registrada" | "reabrir", extra: { encuesta_id?: string; motivo?: string } = {}) => {
    const r = await acciones(api).resolver(p.posible_id, { accion, encuesta_id: extra.encuesta_id ?? null, motivo: extra.motivo ?? "" })
    setMensaje(r.ok ? null : r.mensaje)
    if (r.ok) cambio()
  }
  const detectar = async () => {
    setMensaje("Buscando encuestas en las notas…")
    const r = await acciones(api).detectar()
    setMensaje(r.ok ? `${r.datos.nuevas} notas nuevas.` : r.mensaje)
    if (r.ok) cambio()
  }
  return (
    <div className="enc-posibles">
      <div className="hal-filtros">
        <div className="enc-segmentos" role="group" aria-label="Estado">
          {(["pendiente", "resueltas"] as const).map((e) => (
            <button key={e} type="button" aria-pressed={estado === e} onClick={() => setEstado(e)}>
              {e === "pendiente" ? "Pendientes" : "Resueltas"}
            </button>
          ))}
        </div>
        <button type="button" className="dis-boton dis-boton-suave" onClick={() => void detectar()}>
          Buscar en las notas
        </button>
      </div>
      {mensaje && (
        <p className="terr-nota" role="status">
          {mensaje}
        </p>
      )}
      {lectura.estado === "cargando" && (
        <p className="texto-2" role="status">
          Leyendo las notas…
        </p>
      )}
      {lectura.estado === "error" && <p className="aviso aviso-critico">No se pudieron leer las posibles encuestas.</p>}
      {lectura.estado === "listo" &&
        (lectura.datos.length === 0 ? (
          <p className="texto-2">{estado === "pendiente" ? "No hay notas pendientes." : "Todavía no se resuelve ninguna."}</p>
        ) : (
          <ul className="enc-lista-posibles">
            {lectura.datos.map((p) => (
              <Nota key={p.posible_id} p={p} opciones={opciones} capturar={capturar} resolver={(a, x) => void resolver(p, a, x)} />
            ))}
          </ul>
        ))}
    </div>
  )
}
