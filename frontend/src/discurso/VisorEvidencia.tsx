/**
 * Visor de evidencia (UI-04, UI-10): abre un hecho hasta su documento, su párrafo o su minuto. Es el mismo
 * para toda evidencia (ficha, hallazgos, entregables). Panel lateral sobre la ficha; en el teléfono ocupa
 * toda la pantalla. El fragmento citado va con un vecino a cada lado y marcado con texto, no solo con color.
 * El medio propio se marca siempre (R8). El texto es de uso interno (L-14): no se republica.
 *
 * Desde E5 (sesión 4) también abre los valores de indicador (`indicador_valor`, la evidencia de las reglas de
 * datos): indicador, territorio, periodo, valor, CV, marcas y fuente, con «Ver en la ficha» (`/api/dato`).
 *
 * Una cifra citada se respalda con el párrafo que la contiene, que puede no ser el de su afirmación (8 dic
 * 2026). Si la cifra no está escrita en el documento, se muestra el párrafo de la afirmación y se advierte.
 */
import { Dialog } from "radix-ui"
import { useState } from "react"

import type { crearCliente } from "../api/cliente"
import { useDato } from "../territorial/datos"
import { formatearValor } from "../territorial/formato"
import { Icono } from "../territorial/Icono"
import { type Documento, type Evidencia, type Referencia, useEvidencia } from "./datos"
import { formatearFecha, MedioPropio } from "./Piezas"
import { rotuloDato, rotuloEvidencia, rotuloTipoDocumento, rotuloVerificacion, valorDato } from "./rotulos"
import "./discurso.css"

type Api = ReturnType<typeof crearCliente>

/** Dónde se encontró una cifra citada en su documento (`ubicacion`); no se lista con los demás datos. */
const UBICACION = "ubicacion"

function ubicacionDe(e: Evidencia): string | null {
  return e.datos.find((d) => d.clave === UBICACION)?.valor ?? null
}

function DocumentoEvidencia({ e, documento }: { e: Evidencia; documento: Documento }) {
  const ubicacion = ubicacionDe(e)
  return (
    <section aria-label="Documento">
      <h3>Documento</h3>
      <p className="vis-titulo">{documento.titulo}</p>
      <p className="dis-fuente">
        {documento.medio} {documento.medio_propio && <MedioPropio />} · {rotuloTipoDocumento(documento.tipo)} ·{" "}
        {formatearFecha(documento.fecha)}
        {documento.fecha_dudosa && " (fecha dudosa)"}
      </p>
      {documento.url && (
        <p>
          <a href={documento.url} target="_blank" rel="noopener noreferrer">
            Abrir el original
          </a>
        </p>
      )}
      {ubicacion === "no_aparece" && (
        <p className="aviso aviso-ambar">
          La cifra no aparece en el documento citado: se muestra el párrafo de la afirmación de la que sale.
        </p>
      )}
      {e.localizador && (
        <p className="dis-fuente">
          Se cita en <strong>{e.localizador}</strong>
          {(ubicacion === "vecino" || ubicacion === "documento") && ", el párrafo donde está escrita la cifra"}
        </p>
      )}
      {e.contexto.length > 0 ? (
        <ol className="vis-fragmentos" aria-label="Texto del documento alrededor de la cita">
          {e.contexto.map((f) => (
            <li key={f.localizador} data-destacado={f.destacado}>
              <span className="vis-loc">{f.localizador}</span>
              {f.destacado && <span className="dis-insignia vis-marca">Fragmento citado</span>}
              <p>{f.texto}</p>
              {f.dudoso && <p className="dis-fuente">Este tramo se leyó con dudas.</p>}
            </li>
          ))}
        </ol>
      ) : !documento.texto_disponible ? (
        <p className="terr-nota">El texto de este documento no está guardado: solo se muestra su ficha.</p>
      ) : e.tipo === "evento" ? (
        <p className="terr-nota">Un evento se respalda con el documento completo; no hay un párrafo específico.</p>
      ) : null}
    </section>
  )
}

function Contenido({ e, abrir }: { e: Evidencia; abrir: (r: Referencia) => void }) {
  return (
    <>
      {!e.vigente && <p className="aviso aviso-ambar">Este dato ya no está en el paquete vigente.</p>}
      <blockquote className="vis-cita">{e.resumen}</blockquote>
      <p className="dis-fuente">
        {e.actor && <strong>{e.actor.nombre}</strong>}
        {e.fecha && ` · ${formatearFecha(e.fecha)}`}
        {e.estado_verificacion && ` · ${rotuloVerificacion(e.estado_verificacion)}`}
      </p>
      {e.documento && <DocumentoEvidencia e={e} documento={e.documento} />}
      {!e.documento && e.fuente_url && (
        <p>
          <a href={e.fuente_url} target="_blank" rel="noopener noreferrer">
            Abrir el registro oficial
          </a>
        </p>
      )}
      {e.documento && e.fuente_url && (
        <p>
          <a href={e.fuente_url} target="_blank" rel="noopener noreferrer">
            Abrir la fuente primaria
          </a>
        </p>
      )}
      {e.datos.some((d) => d.clave !== UBICACION) && (
        <section aria-label="Datos">
          <h3>Datos</h3>
          <dl className="vis-datos">
            {e.datos
              .filter((d) => d.clave !== UBICACION)
              .map((d) => (
                <div key={d.clave}>
                  <dt>{rotuloDato(d.clave)}</dt>
                  <dd>{valorDato(d.clave, d.valor ?? null)}</dd>
                </div>
              ))}
          </dl>
        </section>
      )}
      {e.relacionadas.length > 0 && (
        <section aria-label="Relacionado">
          <h3>Relacionado</h3>
          <ul className="vis-relacionadas">
            {e.relacionadas.map((r) => (
              <li key={`${r.tipo}/${r.clave}`}>
                <button type="button" className="dis-boton dis-boton-suave" onClick={() => abrir(r)}>
                  {rotuloEvidencia(r.tipo)} {r.clave}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
      <p className="terr-nota">Texto de uso interno: se cita con su medio, fecha y localizador, y no se republica.</p>
    </>
  )
}

/** Evidencia de las reglas de datos: un valor de indicador, con su origen (RT-02). */
export const VALOR_INDICADOR = "indicador_valor"

const Cargando = () => (
  <p className="texto-2" role="status">
    Abriendo la evidencia…
  </p>
)
const NoSeAbre = () => <p className="aviso aviso-critico">No se pudo abrir esta evidencia.</p>

function LecturaEvidencia({ api, actual, abrir }: { api: Api; actual: Referencia; abrir: (r: Referencia) => void }) {
  const lectura = useEvidencia(api, actual)
  return (
    <>
      <Dialog.Title className="vis-clave">{actual.clave}</Dialog.Title>
      {lectura.estado === "cargando" && <Cargando />}
      {lectura.estado === "error" && <NoSeAbre />}
      {lectura.estado === "listo" && <Contenido e={lectura.datos} abrir={abrir} />}
    </>
  )
}

function LecturaDato({ api, datoId, verFicha }: { api: Api; datoId: number; verFicha?: (cvegeo: string) => void }) {
  const lectura = useDato(api, Number.isInteger(datoId) ? datoId : null)
  if (lectura === null || lectura.estado !== "listo") {
    return (
      <>
        <Dialog.Title className="vis-clave">Valor de indicador</Dialog.Title>
        {lectura?.estado === "cargando" ? <Cargando /> : <NoSeAbre />}
      </>
    )
  }
  const { cifra, territorio, fuente, archivo, metodologia } = lectura.datos
  const unidad = cifra.indicador.unidad
  const filas: [string, string][] = [
    ["Valor", formatearValor(cifra.valor, unidad)],
    ["Zacatecas", cifra.valor_estatal === null ? "sin dato" : formatearValor(cifra.valor_estatal, unidad)],
    ["Lugar", cifra.lugar_estatal === null ? "sin dato" : `${cifra.lugar_estatal} de ${cifra.total_lugares}`],
    ["CV", cifra.cv === null ? "sin dato" : `${cifra.cv} %`],
    ["Periodo", cifra.periodo],
    ...(cifra.periodo_anterior === null
      ? []
      : ([[`Periodo anterior (${cifra.periodo_anterior})`, formatearValor(cifra.valor_anterior, unidad)]] as [string, string][])),
    ["Corte", formatearFecha(cifra.fecha_corte)],
    ["Metodología", metodologia.version],
  ]
  return (
    <>
      <Dialog.Title className="vis-clave">{cifra.indicador.nombre}</Dialog.Title>
      <p className="dis-fuente">
        <strong>{territorio.nombre}</strong> · {cifra.periodo}
      </p>
      {cifra.marcas.length > 0 && (
        <ul className="terr-marcas">
          {cifra.marcas.map((m) => (
            <li key={m.clave}>
              <span aria-hidden="true">▲</span> {m.nombre}
            </li>
          ))}
        </ul>
      )}
      <section aria-label="Datos">
        <h3>Datos</h3>
        <dl className="vis-datos">
          {filas.map(([dt, dd]) => (
            <div key={dt}>
              <dt>{dt}</dt>
              <dd>{dd}</dd>
            </div>
          ))}
        </dl>
      </section>
      <section aria-label="Fuente">
        <h3>Fuente</h3>
        <p>{fuente ? `${fuente.institucion}${fuente.siglas ? ` (${fuente.siglas})` : ""}` : (cifra.fuente ?? "sin fuente")}</p>
        {archivo && (
          <p className="dis-fuente">
            {archivo.conjunto} · {archivo.nombre_original} · huella {archivo.sha256.slice(0, 12)}…
          </p>
        )}
      </section>
      {verFicha && territorio.nivel === "municipio" && (
        <button type="button" className="dis-boton dis-boton-suave" onClick={() => verFicha(territorio.cvegeo)}>
          Ver en la ficha
        </button>
      )}
    </>
  )
}

interface PropsVisor {
  api: Api
  inicial: Referencia
  cerrar: () => void
  /** Si se da, la evidencia de datos ofrece «Ver en la ficha» (UI-10). */
  verFicha?: (cvegeo: string) => void
}

export function VisorEvidencia({ api, inicial, cerrar, verFicha }: PropsVisor) {
  const [camino, setCamino] = useState<Referencia[]>([inicial])
  const actual = camino[camino.length - 1] ?? inicial
  const esDato = actual.tipo === VALOR_INDICADOR

  return (
    <Dialog.Root open onOpenChange={(abierto) => !abierto && cerrar()}>
      <Dialog.Portal>
        <Dialog.Overlay className="vis-fondo" />
        <Dialog.Content className="vis-panel" aria-describedby={undefined}>
          <p className="terr-ventana-ceja">EVIDENCIA · {(esDato ? "Valor de indicador" : rotuloEvidencia(actual.tipo)).toUpperCase()}</p>
          {camino.length > 1 && (
            <button type="button" className="dis-boton dis-boton-suave" onClick={() => setCamino(camino.slice(0, -1))}>
              Volver
            </button>
          )}
          {esDato ? (
            <LecturaDato key={actual.clave} api={api} datoId={Number(actual.clave)} verFicha={verFicha} />
          ) : (
            <LecturaEvidencia key={`${actual.tipo}/${actual.clave}`} api={api} actual={actual} abrir={(r) => setCamino([...camino, r])} />
          )}
          <Dialog.Close className="terr-ventana-cerrar" aria-label="Cerrar">
            <Icono nombre="cerrar" tamano={16} />
          </Dialog.Close>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
