/**
 * Bandeja de hallazgos (UI-10; RF-G-10, RF-M1-11, R7; diseño del 6 nov 2026, rehecho en C-39). Dentro
 * del armazón (que pone el título de la pantalla): lista a la izquierda y detalle a la derecha, cada uno con su
 * propio desplazamiento (en el teléfono, el detalle se abre encima con «Volver»). Pestañas Borradores, Revisados
 * y Descartados con su conteo; dentro, un bloque plegable por tipo con su conteo y su ayuda ⓘ; los caducados se
 * ocultan salvo con «Mostrar caducados». El buscador filtra en el navegador por texto, tipo, clave y confianza.
 *
 * Cada tarjeta de la lista lleva la clave, la oración y la confianza en barras; el tipo ya lo dice su bloque.
 * El detalle abre con el título corto (el tipo y su sujeto) y la oración completa; debajo, en celdas separadas,
 * la confianza (en barras, con su texto), la caducidad, la regla que lo produjo (R7) y el origen; lo revisado
 * lleva su sello. Cada pieza de evidencia se despliega aquí mismo con su resumen y se abre completa en el visor
 * lateral (documento, párrafo o minuto; o el valor de indicador). Revisar es directo; descartar y reemplazar
 * piden confirmación en un cuadro propio; corregir abre un formulario aquí. Los hallazgos describen patrones
 * (R10, R11): nada sale de VETA sin revisión de una persona.
 */
import { AlertDialog, Dialog, Tabs } from "radix-ui"
import { type ReactNode, useEffect, useRef, useState } from "react"

import type { crearCliente } from "../api/cliente"
import { type Referencia, useEvidencia } from "../discurso/datos"
import { formatearFecha, MedioPropio } from "../discurso/Piezas"
import { rotuloEvidencia, rotuloVerificacion } from "../discurso/rotulos"
import { VALOR_INDICADOR, VisorEvidencia } from "../discurso/VisorEvidencia"
import { rutaEntregable } from "../entregables/datos"
import { useDato } from "../territorial/datos"
import { formatearValor } from "../territorial/formato"
import {
  type Accion,
  type Confianza,
  type EstadoBandeja,
  ejecutar,
  type HallazgoDetalle,
  type HallazgoResumen,
  useBandeja,
  useHallazgo,
} from "./datos"
import {
  coincide,
  rotuloConfianza,
  rotuloEstado,
  rotuloMotivo,
  rotuloOrigen,
  rotuloTipo,
  sujetoHallazgo,
  TIPOS_HALLAZGO,
} from "./rotulos"
import {
  agruparTarjetas,
  BANDAS,
  bandaDe,
  colorDe,
  cuerpoDe,
  diasDesde,
  FAMILIAS,
  familiaDe,
  masFuerte,
  masRelevantes,
  SUBGRUPOS,
  subgrupoDe,
  tituloDe,
} from "./tarjetas"
import "../discurso/discurso.css"
import "../territorial/territorial.css"
import "./hallazgos.css"
import "./bandeja.css"

type Api = ReturnType<typeof crearCliente>

const PESTANAS: { estado: EstadoBandeja; nombre: string }[] = [
  { estado: "borrador", nombre: "Borradores" },
  { estado: "revisado", nombre: "Revisados" },
  { estado: "descartado", nombre: "Descartados" },
]
const CONFIANZAS = ["alta", "media", "baja"] as const

/** La confianza en tres barras, siempre con su texto: las llenas son sólidas y las vacías, solo contorno. */
function BarrasConfianza({ nivel }: { nivel: string }) {
  const llenas = CONFIANZAS.length - (CONFIANZAS as readonly string[]).indexOf(nivel)
  return (
    <span className="hal-confianza">
      <span className="hal-barras" aria-hidden="true">
        {CONFIANZAS.map((c, i) => (
          <span key={c} data-llena={i < llenas && llenas <= CONFIANZAS.length ? "si" : "no"} />
        ))}
      </span>
      {rotuloConfianza(nivel)}
    </span>
  )
}

function Insignias({ h }: { h: HallazgoResumen }) {
  if (h.comparable !== false && h.marcas.length === 0 && !h.caducado) return null
  return (
    <p className="hal-insignias">
      {h.comparable === false && <span className="dis-insignia">Bases no comparables</span>}
      {h.marcas.map((m) => (
        <span key={m} className="dis-insignia dis-propio">
          {m.replaceAll("_", " ")}
        </span>
      ))}
      {h.caducado && <span className="dis-insignia hal-caducado">Caducado: {rotuloMotivo(h.motivo_caducidad)}</span>}
    </p>
  )
}

// ------------------------------------------------------------------------------------------------ lista

function porSubgrupo(hs: HallazgoResumen[]): Map<string, HallazgoResumen[]> {
  const m = new Map<string, HallazgoResumen[]>()
  for (const h of hs) m.set(subgrupoDe(h), [...(m.get(subgrupoDe(h)) ?? []), h])
  return m
}

const nombreSubgrupo = (clave: string) => SUBGRUPOS.find((g) => g.clave === clave)?.nombre ?? clave
const rotuloAtencion = (a: string | null | undefined) =>
  a === "informacion_nueva" ? "Llegó información nueva" : a === "evidencia_retirada" ? "Evidencia retirada" : ""

function hace(fecha: string): string {
  const n = diasDesde(fecha)
  return n === 0 ? "hoy" : n === 1 ? "hace 1 día" : `hace ${n} días`
}

const recorta = (t: string, n: number) => (t.length > n ? `${t.slice(0, n)}…` : t)

/** Portada oscura, como «Mi estado»: las cifras de la pestaña, el reparto por familia y lo más relevante. */
function Portada({ hallazgos, conteos, elegir }: { hallazgos: HallazgoResumen[]; conteos: { borrador: number; revisado: number }; elegir: (id: string) => void }) {
  const nuevos = hallazgos.filter((h) => bandaDe(h.fecha) === "nuevo").length
  const marcados = hallazgos.filter((h) => h.atencion).length
  const grupos = porSubgrupo(hallazgos)
  const porFamilia = FAMILIAS.map((f) => ({
    ...f,
    n: SUBGRUPOS.filter((g) => g.familia === f.clave).reduce((t, g) => t + (grupos.get(g.clave)?.length ?? 0), 0),
  })).filter((f) => f.n > 0)
  const total = porFamilia.reduce((t, f) => t + f.n, 0)
  const top = masRelevantes(hallazgos)
  return (
    <section className="hb-portada" aria-labelledby="hb-titulo">
      <p className="hb-ceja">
        <span>Bandeja de hallazgos</span>
        <span>
          «Nuevo»: <b>últimos 7 días</b>
        </span>
      </p>
      <h2 id="hb-titulo" className="hb-h1">
        ¿Qué cambió y qué falta revisar?
      </h2>
      <p className="hb-bajada">
        Los hallazgos describen patrones de lo que se publica y de los datos oficiales: no son encuestas ni opinión medida. Nada sale a un
        entregable sin la revisión de una persona (R7).
      </p>
      <div className="hb-p-rejilla">
        <div className="hb-cifras">
          <div className="hb-cifra">
            <span className="hb-cifra-et">Nuevos</span>
            <span className="hb-cifra-v">{nuevos}</span>
            <span className="hb-cifra-d">de los últimos 7 días</span>
          </div>
          <div className="hb-cifra">
            <span className="hb-cifra-et">Por revisar</span>
            <span className="hb-cifra-v">{conteos.borrador}</span>
            <span className="hb-cifra-d">en borrador</span>
          </div>
          <div className="hb-cifra hb-cifra-hueca">
            <span className="hb-cifra-et">Revisados</span>
            <span className="hb-cifra-v">{conteos.revisado}</span>
            <span className="hb-cifra-d">pueden salir en un entregable</span>
          </div>
          {total > 0 && (
            <div className="hb-fam-res">
              <span className="hb-cifra-et">Por familia</span>
              <span className="hb-tira" aria-hidden="true">
                {porFamilia.map((f) => (
                  <i key={f.clave} style={{ flexGrow: f.n, background: f.color }} />
                ))}
              </span>
              <ul>
                {porFamilia.map((f) => (
                  <li key={f.clave}>
                    <i className="hb-clave" style={{ background: f.color }} aria-hidden="true" /> {f.nombre} <b>{f.n}</b>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {marcados > 0 && (
            <p className="hb-marcados">
              <span aria-hidden="true">▲</span> <b>{marcados}</b> {marcados === 1 ? "hallazgo escrito por una persona tiene" : "hallazgos escritos por una persona tienen"} información nueva o evidencia retirada
            </p>
          )}
        </div>
        <div className="hb-top">
          <h3>
            <span>Lo más relevante hoy</span>
            <small>Lo marcado y, de lo nuevo, lo más fuerte de cada tipo</small>
          </h3>
          {top.length === 0 ? (
            <p className="hb-cifra-d">Nada nuevo en esta pestaña.</p>
          ) : (
            <ol>
              {top.map((h, i) => (
                <li key={h.hallazgo_id}>
                  <button type="button" onClick={() => elegir(h.hallazgo_id)}>
                    <span className="hb-num" aria-hidden="true">
                      {i + 1}
                    </span>
                    <span>
                      <span className="hb-tt">{tituloDe(h) || nombreSubgrupo(subgrupoDe(h))}</span>
                      <span className="hb-dd">{recorta(h.oracion, 140)}</span>
                      <span className="hb-tp">
                        {nombreSubgrupo(subgrupoDe(h))} · {h.hallazgo_id}
                        {h.atencion ? ` · ${rotuloAtencion(h.atencion)}` : ""}
                      </span>
                    </span>
                  </button>
                </li>
              ))}
            </ol>
          )}
        </div>
      </div>
    </section>
  )
}

interface PropsFichas {
  hallazgos: HallazgoResumen[]
  actual: string | null
  elegir: (subgrupo: string | null) => void
}

/** Fichas por familia y subgrupo con su conteo y sus nuevos. Arriba de la lista; al bajar, en el cajón. */
function Fichas({ hallazgos, actual, elegir }: PropsFichas) {
  const grupos = porSubgrupo(hallazgos)
  return (
    <nav className="hb-fichas-lista" aria-label="Tipos de hallazgo">
      <div className="hb-fam">
        <span className="hb-fam-et">Todo</span>
        <span className="hb-fam-ch">
          <button type="button" className="hb-ficha hb-ficha-gral" aria-pressed={actual === null} onClick={() => elegir(null)}>
            Vista general <span className="hb-n">{hallazgos.length}</span>
          </button>
        </span>
      </div>
      {FAMILIAS.map((f) => {
        const subs = SUBGRUPOS.filter((g) => g.familia === f.clave && (grupos.get(g.clave)?.length ?? 0) > 0)
        if (subs.length === 0) return null
        return (
          <div key={f.clave} className="hb-fam">
            <span className="hb-fam-et">
              <i style={{ background: f.color }} aria-hidden="true" />
              {f.nombre}
            </span>
            <span className="hb-fam-ch">
              {subs.map((g) => {
                const hs = grupos.get(g.clave) ?? []
                const nuevos = hs.filter((h) => bandaDe(h.fecha) === "nuevo").length
                return (
                  <button
                    key={g.clave}
                    type="button"
                    className="hb-ficha"
                    style={colorDe(g.clave)}
                    aria-pressed={actual === g.clave}
                    onClick={() => elegir(g.clave)}
                  >
                    <span className="hb-gl" aria-hidden="true">
                      {g.icono}
                    </span>
                    {g.nombre} <span className="hb-n">{hs.length}</span>
                    {nuevos > 0 && <span className="hb-nv">{nuevos} nuevos</span>}
                  </button>
                )
              })}
            </span>
          </div>
        )
      })}
    </nav>
  )
}

/** Una fila de la vista general: ícono, nombre, conteo, nuevos y el más fuerte como muestra. */
function Fila({ clave, hs, elegir }: { clave: string; hs: HallazgoResumen[]; elegir: (s: string) => void }) {
  const g = SUBGRUPOS.find((x) => x.clave === clave)
  if (!g) return null
  const nuevos = hs.filter((h) => bandaDe(h.fecha) === "nuevo").length
  const muestra = masFuerte(hs)
  return (
    <li>
      <button type="button" className="hb-fila" style={colorDe(clave)} onClick={() => elegir(clave)}>
        <span className="hb-fi-ico" aria-hidden="true">
          {g.icono}
        </span>
        <span className="hb-fi-nom">
          <b>{g.nombre}</b> <small>{g.ayuda}</small>
        </span>{" "}
        <span className="hb-fi-cnt">
          <b>{hs.length}</b> {hs.length === 1 ? "hallazgo" : "hallazgos"}
        </span>{" "}
        <span className="hb-fi-nue">{nuevos > 0 ? <span className="hb-nuevo">{nuevos} nuevos</span> : "Sin nuevos"}</span>{" "}
        {muestra && (
          <span className="hb-fi-mue">
            <span className="hb-et">El más fuerte</span>
            <span className="hb-tt">{tituloDe(muestra) || muestra.hallazgo_id}</span>
            <span className="hb-dd">{muestra.oracion}</span>
          </span>
        )}
        <span className="hb-fi-ir" aria-hidden="true">
          →
        </span>
      </button>
    </li>
  )
}

/** Vista general cerrada: Criterio humano en su franja y, debajo, una fila por tipo dentro de su familia. */
function VistaGeneral({ hallazgos, elegir }: { hallazgos: HallazgoResumen[]; elegir: (subgrupo: string) => void }) {
  const grupos = porSubgrupo(hallazgos)
  const humanos = grupos.get("humano") ?? []
  return (
    <div className="hb-general">
      {humanos.length > 0 && (
        <section className="hb-franja" aria-label="Criterio humano">
          <div className="hb-franja-cab">
            <span className="hb-franja-ico" aria-hidden="true">
              ✎
            </span>
            <div>
              <p className="hb-rel">Criterio humano</p>
              <h2>Lo que escribió una persona o trajo el paquete</h2>
              <p>Son los de mayor valor: interpretaciones con evidencia. Ninguna regla los vuelve a revisar; VETA los marca si llega información nueva.</p>
            </div>
          </div>
          <ul className="hb-filas">
            <Fila clave="humano" hs={humanos} elegir={elegir} />
          </ul>
        </section>
      )}
      {FAMILIAS.filter((f) => f.clave !== "humano").map((f) => {
        const subs = SUBGRUPOS.filter((g) => g.familia === f.clave && (grupos.get(g.clave)?.length ?? 0) > 0)
        if (subs.length === 0) return null
        return (
          <section key={f.clave} className="hb-vg-fam" aria-label={f.nombre}>
            <h2>
              <i style={{ background: f.color }} aria-hidden="true" />
              {f.nombre}
            </h2>
            <ul className="hb-filas">
              {subs.map((g) => (
                <Fila key={g.clave} clave={g.clave} hs={grupos.get(g.clave) ?? []} elegir={elegir} />
              ))}
            </ul>
          </section>
        )
      })}
    </div>
  )
}

interface PropsTarjeta {
  grupo: HallazgoResumen[]
  elegido: string | null
  elegir: (id: string) => void
  marcados: Set<string> | null
  marcar: (id: string) => void
}

/** Una tarjeta: el tipo, la antigüedad, el título y la oración (botón que abre el detalle), la pieza de su
 * regla y, si es una alerta agrupada, sus corridas anteriores. */
function Tarjeta({ grupo, elegido, elegir, marcados, marcar }: PropsTarjeta) {
  const [h, ...antes] = grupo
  if (!h) return null
  const sub = subgrupoDe(h)
  const g = SUBGRUPOS.find((x) => x.clave === sub)
  const pieza = cuerpoDe(h)
  const atencion = rotuloAtencion(h.atencion)
  const dias = diasDesde(h.fecha)
  const titulo = tituloDe(h)
  return (
    <li className={`hal-item hb-hal${sub === "humano" ? " hb-humano" : ""}`} style={colorDe(sub)} data-atencion={atencion ? "si" : "no"}>
      <div className="hb-hal-cab">
        <span className="hb-tipo">
          <b aria-hidden="true">{g?.icono}</b> {g?.nombre}
        </span>
        {h.origen === "importado" && <span className="hb-insig">Del paquete</span>}
        {h.origen === "persona" && <span className="hb-insig">Corregido por una persona</span>}
        <span className="hb-edad">
          {bandaDe(h.fecha) === "nuevo" && <span className="hb-nuevo">Nuevo</span>}
          {h.caducado ? `Caducado: ${rotuloMotivo(h.motivo_caducidad)}` : `${formatearFecha(h.fecha)} · ${hace(h.fecha)}`}
          <span className="hb-pista" aria-hidden="true">
            <i style={{ width: `${Math.min(100, (dias / 60) * 100)}%` }} />
          </span>
        </span>
      </div>
      <button type="button" className="hal-boton-item hb-abrir" aria-current={elegido === h.hallazgo_id ? "true" : undefined} onClick={() => elegir(h.hallazgo_id)}>
        {titulo && <span className="hb-titulo">{titulo}</span>}
        <span className="hal-oracion-corta">{h.oracion}</span>
        <span className="hb-meta">
          <BarrasConfianza nivel={h.confianza} />
          {h.comparable === false && <span>Bases no comparables</span>}
          {atencion && (
            <span className="hb-atencion">
              <span aria-hidden="true">▲</span> {atencion}
            </span>
          )}
          {antes.length > 0 && <span>{antes.length + 1} corridas</span>}
          <span className="hal-clave">{h.hallazgo_id}</span>
          <span className="hb-ver">Ver detalle y evidencia →</span>
        </span>
      </button>
      {pieza && <div className="hb-pieza">{pieza}</div>}
      {antes.length > 0 && (
        <details className="hb-corridas">
          <summary>Corridas anteriores ({antes.length})</summary>
          <ol>
            {antes.map((x) => (
              <li key={x.hallazgo_id}>
                <span className="hb-f">{formatearFecha(x.fecha)}</span>
                <span>{recorta(x.oracion, 120)}</span>
                <button type="button" className="hal-enlace" onClick={() => elegir(x.hallazgo_id)}>
                  {x.hallazgo_id}
                </button>
              </li>
            ))}
          </ol>
        </details>
      )}
      {marcados && h.exportable && (
        <label className="hb-exportar">
          <input type="checkbox" checked={marcados.has(h.hallazgo_id)} onChange={() => marcar(h.hallazgo_id)} aria-label={`Marcar ${h.hallazgo_id} para exportar`} />
          Incluir en la exportación
        </label>
      )}
    </li>
  )
}

/** Un tipo abierto: su encabezado y sus bandas de antigüedad, con las tarjetas en dos columnas. */
function TipoAbierto({ clave, hs, volver, ...resto }: { clave: string; hs: HallazgoResumen[]; volver: (() => void) | null } & Omit<PropsTarjeta, "grupo">) {
  const g = SUBGRUPOS.find((x) => x.clave === clave)
  const f = familiaDe(clave)
  const id = `hal-sub-${clave}`
  return (
    <section className="hal-grupo hb-tipo-abierto" aria-labelledby={id}>
      <header className="hb-cab-tipo" style={colorDe(clave)}>
        <span className="hb-fi-ico" aria-hidden="true">
          {g?.icono}
        </span>
        <div>
          <p className="hb-rel">{f.nombre}</p>
          <h2 id={id}>
            {g?.nombre ?? clave} <span className="hal-conteo">({hs.length})</span>
          </h2>
          {g && <p>{g.ayuda}</p>}
        </div>
        {volver && (
          <button type="button" className="dis-boton dis-boton-suave" onClick={volver}>
            Volver a la vista general
          </button>
        )}
      </header>
      {hs.length === 0 && <p className="texto-2 hal-vacio">No hay hallazgos de este tipo en esta pestaña.</p>}
      {BANDAS.map((b) => {
        const de = hs.filter((h) => bandaDe(h.fecha) === b.clave)
        if (de.length === 0) return null
        return (
          <section key={b.clave} className="hb-banda-sec" aria-label={`${g?.nombre ?? clave}: ${b.nombre}`}>
            <div className={`hb-banda hb-banda-${b.clave}`}>
              <span className="hb-banda-ico" aria-hidden="true">
                {b.icono}
              </span>
              <div>
                <h3>{b.nombre}</h3>
                <p>{b.ayuda}</p>
              </div>
              <span className="hb-banda-n">
                {de.length} {de.length === 1 ? "hallazgo" : "hallazgos"}
              </span>
            </div>
            <ul className="hb-rejilla">
              {agruparTarjetas(de).map((grupo) => (
                <Tarjeta key={grupo[0]?.hallazgo_id} grupo={grupo} {...resto} />
              ))}
            </ul>
          </section>
        )
      })}
    </section>
  )
}

interface PropsLista {
  hallazgos: HallazgoResumen[]
  total: number
  subgrupo: string | null
  filtrando: boolean
  quitarFiltros: () => void
  elegirSubgrupo: (s: string | null) => void
  elegido: string | null
  elegir: (id: string) => void
  marcados: Set<string> | null
  marcar: (id: string) => void
}

function Lista({ hallazgos, total, subgrupo, filtrando, quitarFiltros, elegirSubgrupo, ...resto }: PropsLista) {
  if (total === 0) return <p className="hb-sin-res">No hay hallazgos en esta pestaña.</p>
  if (hallazgos.length === 0)
    return (
      <div className="hb-sin-res">
        <p>Ningún hallazgo de esta pestaña coincide con la búsqueda.</p>
        <button type="button" className="dis-boton dis-boton-suave" onClick={quitarFiltros}>
          Quitar filtros
        </button>
      </div>
    )
  // Vista general cerrada, salvo que se esté buscando: entonces se abren los tipos que coinciden.
  if (subgrupo === null && !filtrando) return <VistaGeneral hallazgos={hallazgos} elegir={elegirSubgrupo} />
  const grupos = porSubgrupo(hallazgos)
  const subs = subgrupo === null ? SUBGRUPOS.filter((g) => grupos.has(g.clave)) : SUBGRUPOS.filter((g) => g.clave === subgrupo)
  return (
    <>
      {subs.map((g) => (
        <TipoAbierto
          key={g.clave}
          clave={g.clave}
          hs={grupos.get(g.clave) ?? []}
          volver={subgrupo === null ? null : () => elegirSubgrupo(null)}
          {...resto}
        />
      ))}
    </>
  )
}

// ---------------------------------------------------------------------------------------------- detalle

function Corregir({ h, guardar, cancelar }: { h: HallazgoDetalle; guardar: (a: Accion) => void; cancelar: () => void }) {
  const [oracion, setOracion] = useState(h.oracion)
  const [tipo, setTipo] = useState(h.tipo)
  const [confianza, setConfianza] = useState(h.confianza)
  return (
    <form
      className="hal-formulario"
      aria-label="Corregir el hallazgo"
      onSubmit={(ev) => {
        ev.preventDefault()
        guardar({
          accion: "corregir",
          oracion: oracion.trim(),
          tipo: tipo === h.tipo ? null : tipo,
          confianza: confianza === h.confianza ? null : (confianza as Confianza),
        })
      }}
    >
      <label htmlFor={`${h.hallazgo_id}-oracion`}>Oración</label>
      <textarea id={`${h.hallazgo_id}-oracion`} value={oracion} onChange={(ev) => setOracion(ev.target.value)} rows={4} required maxLength={2000} />
      <p className="terr-nota">Con la misma evidencia: cada número de la oración debe estar en ella.</p>
      <label htmlFor={`${h.hallazgo_id}-tipo`}>Tipo</label>
      <select id={`${h.hallazgo_id}-tipo`} value={tipo} onChange={(ev) => setTipo(ev.target.value)}>
        {TIPOS_HALLAZGO.map((t) => (
          <option key={t.clave} value={t.clave}>
            {t.nombre}
          </option>
        ))}
      </select>
      <label htmlFor={`${h.hallazgo_id}-confianza`}>Confianza</label>
      <select id={`${h.hallazgo_id}-confianza`} value={confianza} onChange={(ev) => setConfianza(ev.target.value)}>
        {CONFIANZAS.map((c) => (
          <option key={c} value={c}>
            {rotuloConfianza(c)}
          </option>
        ))}
      </select>
      <div className="hal-acciones">
        <button type="submit" className="dis-boton" disabled={oracion.trim() === ""}>
          Guardar corrección
        </button>
        <button type="button" className="dis-boton dis-boton-suave" onClick={cancelar}>
          Cancelar
        </button>
      </div>
    </form>
  )
}

interface PropsConfirmar {
  abierto: boolean
  cerrar: () => void
  titulo: string
  descripcion: string
  accion: string
  confirmar: () => void
  listo?: boolean
  children?: ReactNode
}

/** Cuadro de confirmación propio (no una alerta del navegador). */
function Confirmar({ abierto, cerrar, titulo, descripcion, accion, confirmar, listo = true, children }: PropsConfirmar) {
  return (
    <AlertDialog.Root open={abierto} onOpenChange={(a) => !a && cerrar()}>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className="vis-fondo" />
        <AlertDialog.Content className="hal-confirmar">
          <AlertDialog.Title>{titulo}</AlertDialog.Title>
          <AlertDialog.Description className="texto-2">{descripcion}</AlertDialog.Description>
          {children}
          <div className="hal-acciones">
            <AlertDialog.Action className="dis-boton" onClick={confirmar} disabled={!listo}>
              {accion}
            </AlertDialog.Action>
            <AlertDialog.Cancel className="dis-boton dis-boton-suave">Cancelar</AlertDialog.Cancel>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  )
}

function Sustitutos({ api, actual, elegido, elegir }: { api: Api; actual: string; elegido: string; elegir: (id: string) => void }) {
  const lectura = useBandeja(api, { estado: null, caducados: false }, 0)
  const opciones = lectura?.estado === "listo" ? lectura.datos.hallazgos.filter((h) => h.hallazgo_id !== actual) : []
  return (
    <div className="hal-sustituto">
      <label htmlFor={`${actual}-sustituto`}>Hallazgo que toma su lugar</label>
      <select id={`${actual}-sustituto`} value={elegido} onChange={(ev) => elegir(ev.target.value)}>
        <option value="">Elige un hallazgo…</option>
        {opciones.map((h) => (
          <option key={h.hallazgo_id} value={h.hallazgo_id}>
            {h.hallazgo_id} · {h.oracion.length > 90 ? `${h.oracion.slice(0, 90)}…` : h.oracion}
          </option>
        ))}
      </select>
    </div>
  )
}

/** Resumen de un valor de indicador, dentro de su pieza desplegada. Se lee al desplegar. */
function ResumenDato({ api, datoId }: { api: Api; datoId: number }) {
  const lectura = useDato(api, Number.isInteger(datoId) ? datoId : null)
  if (lectura?.estado === "cargando")
    return (
      <p className="hal-pieza-estado" role="status">
        Leyendo la evidencia…
      </p>
    )
  if (lectura?.estado !== "listo") return <p className="hal-pieza-estado">No se pudo leer esta evidencia.</p>
  const { cifra, territorio, fuente } = lectura.datos
  const filas: [string, string][] = [
    ["Indicador", cifra.indicador.nombre],
    ["Territorio", territorio.nombre],
    ["Valor", formatearValor(cifra.valor, cifra.indicador.unidad)],
    ["Periodo", cifra.periodo],
    ["Fuente", fuente ? `${fuente.institucion}${fuente.siglas ? ` (${fuente.siglas})` : ""}` : (cifra.fuente ?? "sin fuente")],
    ["Corte", formatearFecha(cifra.fecha_corte)],
  ]
  return (
    <dl className="hal-pieza-datos">
      {filas.map(([dt, dd]) => (
        <div key={dt}>
          <dt>{dt}</dt>
          <dd>{dd}</dd>
        </div>
      ))}
    </dl>
  )
}

/** Resumen de un hecho del discurso (afirmación, propuesta, cifra, evento…), dentro de su pieza desplegada. */
function ResumenHecho({ api, referencia }: { api: Api; referencia: Referencia }) {
  const lectura = useEvidencia(api, referencia)
  if (lectura.estado === "cargando")
    return (
      <p className="hal-pieza-estado" role="status">
        Leyendo la evidencia…
      </p>
    )
  if (lectura.estado !== "listo") return <p className="hal-pieza-estado">No se pudo leer esta evidencia.</p>
  const e = lectura.datos
  const filas: [string, ReactNode][] = [
    ...(e.actor ? ([["Actor", e.actor.nombre]] as [string, ReactNode][]) : []),
    ...(e.fecha ? ([["Fecha", formatearFecha(e.fecha)]] as [string, ReactNode][]) : []),
    ...(e.estado_verificacion ? ([["Verificación", rotuloVerificacion(e.estado_verificacion)]] as [string, ReactNode][]) : []),
    ...(e.documento
      ? ([
          [
            "Medio",
            <>
              {e.documento.medio} {e.documento.medio_propio && <MedioPropio />}
            </>,
          ],
          ["Documento", e.documento.titulo],
        ] as [string, ReactNode][])
      : []),
    ...(e.localizador ? ([["Se cita en", e.localizador]] as [string, ReactNode][]) : []),
  ]
  return (
    <>
      {!e.vigente && <p className="hal-pieza-estado">Este dato ya no está en el paquete vigente.</p>}
      <blockquote className="hal-pieza-cita">{e.resumen}</blockquote>
      {filas.length > 0 && (
        <dl className="hal-pieza-datos">
          {filas.map(([dt, dd]) => (
            <div key={dt}>
              <dt>{dt}</dt>
              <dd>{dd}</dd>
            </div>
          ))}
        </dl>
      )}
    </>
  )
}

interface PropsPieza {
  api: Api
  id: string
  referencia: Referencia
  abierta: boolean
  alternar: () => void
  abrirEvidencia: (r: Referencia) => void
}

/** Una pieza de evidencia: se despliega aquí con su resumen y se abre completa en el visor. */
function Pieza({ api, id, referencia, abierta, alternar, abrirEvidencia }: PropsPieza) {
  const esDato = referencia.tipo === VALOR_INDICADOR
  const tipo = esDato ? "Valor de indicador" : rotuloEvidencia(referencia.tipo)
  return (
    <li className="hal-pieza" data-abierta={abierta ? "si" : "no"}>
      <div className="hal-pieza-cabeza">
        <button type="button" className="hal-pieza-boton" aria-expanded={abierta} aria-controls={id} onClick={alternar}>
          <span className="hal-flecha" aria-hidden="true" />
          <span className="hal-pieza-tipo">{tipo}</span>{" "}
          <span className="hal-pieza-clave">{referencia.clave}</span>
        </button>
        <button type="button" className="dis-boton dis-boton-suave hal-pieza-ver" onClick={() => abrirEvidencia(referencia)}>
          Ver evidencia
          <span className="sr-only">
            : {tipo} {referencia.clave}
          </span>
        </button>
      </div>
      <div id={id} className="hal-pieza-cuerpo" hidden={!abierta}>
        {abierta && (esDato ? <ResumenDato api={api} datoId={Number(referencia.clave)} /> : <ResumenHecho api={api} referencia={referencia} />)}
      </div>
    </li>
  )
}

/** La marca de un hallazgo sin regla: qué llegó o qué se retiró, con enlace a cada pieza. */
function Atencion({ h, abrirEvidencia }: { h: HallazgoDetalle; abrirEvidencia: (r: Referencia) => void }) {
  const detalle = (h.atencion_detalle ?? {}) as { referencias?: { tipo: string; clave: string }[]; total?: number }
  const refs = detalle.referencias ?? []
  const total = detalle.total ?? refs.length
  return (
    <div className="aviso aviso-ambar hal-aviso-atencion" role="note">
      <p>
        <span aria-hidden="true">▲ </span>
        <strong>{rotuloAtencion(h.atencion)}</strong>
        {h.atencion_en && <> el {formatearFecha(h.atencion_en.slice(0, 10))}</>}.{" "}
        {h.atencion === "informacion_nueva"
          ? "Compara lo nuevo con lo que dice el hallazgo y decide: revisarlo otra vez, corregirlo o descartarlo."
          : "Parte de su evidencia ya no está vigente. Mientras no lo revises, no sale en los entregables."}
      </p>
      {refs.length > 0 && (
        <ul>
          {refs.map((r) => (
            <li key={`${r.tipo}/${r.clave}`}>
              <button type="button" className="hal-enlace" onClick={() => abrirEvidencia({ tipo: r.tipo, clave: r.clave } as Referencia)}>
                {rotuloEvidencia(r.tipo)} {r.clave}
              </button>
            </li>
          ))}
          {total > refs.length && <li>y {total - refs.length} más</li>}
        </ul>
      )}
    </div>
  )
}

interface PropsDetalle {
  api: Api
  h: HallazgoDetalle
  /** Las otras corridas de su tarjeta (alertas agrupadas): revisar el hallazgo las revisa también. */
  companeros?: string[]
  hecho: (vigente: string) => void
  elegir: (id: string) => void
  abrirEvidencia: (r: Referencia) => void
  volver: () => void
}

function Detalle({ api, h, companeros = [], hecho, elegir, abrirEvidencia, volver }: PropsDetalle) {
  const [modo, setModo] = useState<"ver" | "corregir" | "descartar" | "reemplazar" | "revisar" | "devolver">("ver")
  const [sustituto, setSustituto] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [ocupado, setOcupado] = useState(false)
  const [abiertas, setAbiertas] = useState<Set<string>>(new Set())
  const idOracion = `hal-oracion-${h.hallazgo_id}`
  const sujeto = sujetoHallazgo(h)
  const piezas = h.evidencia.map((e) => {
    const clave = e.tipo === VALOR_INDICADOR ? String(e.referencia_id) : e.clave
    return { llave: `${e.tipo}/${e.referencia_id}`, referencia: { tipo: e.tipo, clave } as Referencia }
  })
  const todasAbiertas = piezas.length > 0 && piezas.every((p) => abiertas.has(p.llave))
  const alternarPieza = (llave: string) => {
    const nuevo = new Set(abiertas)
    if (nuevo.has(llave)) nuevo.delete(llave)
    else nuevo.add(llave)
    setAbiertas(nuevo)
  }

  const hacer = async (a: Accion) => {
    setOcupado(true)
    setError(null)
    const r = await ejecutar(api, h.hallazgo_id, a)
    if (!("error" in r) && a.accion === "revisar") {
      // Decisión del 8 dic 2026: revisar una alerta agrupada revisa todas sus corridas.
      for (const otro of companeros) await ejecutar(api, otro, a)
    }
    setOcupado(false)
    if ("error" in r) {
      setError(r.error)
      return
    }
    setModo("ver")
    hecho(r.hallazgo.hallazgo_id)
  }

  // Celdas del detalle: rótulo, valor y, si hace falta, una línea secundaria.
  const celdas: [string, ReactNode, ReactNode?][] = [
    ["Confianza", <BarrasConfianza key="c" nivel={h.confianza} />],
    [
      "Antigüedad",
      h.caducado ? `Caducó: ${rotuloMotivo(h.motivo_caducidad)}` : `${formatearFecha(h.fecha)} · ${hace(h.fecha)}`,
      h.evento_caducidad ? <>Se vuelve a revisar si: {h.evento_caducidad}</> : undefined,
    ],
    ["Regla que lo produjo", h.regla ? `${rotuloTipo(h.regla)} (${h.regla})` : "Ninguna: viene del paquete del discurso"],
    ["Origen", rotuloOrigen(h.origen), <>Fecha del hallazgo: {formatearFecha(h.fecha)}</>],
    ...(h.revisado_en && h.estado !== "revisado"
      ? ([["Revisado", formatearFecha(h.revisado_en.slice(0, 10))]] as [string, ReactNode][])
      : []),
    ...(h.actores.length > 0 ? ([["Actores", h.actores.map((a) => a.nombre).join(", ")]] as [string, ReactNode][]) : []),
    ...(h.temas.length > 0 ? ([["Temas", h.temas.map((t) => t.nombre).join(", ")]] as [string, ReactNode][]) : []),
  ]

  return (
    <article className="hal-detalle-tarjeta" aria-labelledby={idOracion}>
      <header className="hal-detalle-cabeza">
        <button type="button" className="hal-volver" onClick={volver}>
          Volver a la lista
        </button>
        <h2 className="hal-titulo-corto">
          <span className="hal-titulo-tipo">
            {rotuloTipo(h.tipo)}
            {sujeto.length > 0 && <span className="sr-only">:</span>}
          </span>
          {sujeto.length > 0 && <> <span className="hal-titulo-sujeto">{sujeto.join(", ")}</span></>}
        </h2>
        <p className="hal-detalle-clave">
          <span>{h.hallazgo_id}</span>
          {h.estado !== "revisado" && <span className="hal-detalle-estado">{rotuloEstado(h.estado)}</span>}
        </p>
      </header>

      <div className="hal-detalle-cuerpo">
        <div className="hal-principal">
          {h.estado === "revisado" && (
            <p className="hal-sello">
              <span aria-hidden="true">✓</span> Revisado
              {h.revisado_en && <time dateTime={h.revisado_en.slice(0, 10)}>{formatearFecha(h.revisado_en.slice(0, 10))}</time>}
            </p>
          )}
          <p id={idOracion} className="hal-oracion">
            {h.oracion}
          </p>
          <Insignias h={h} />
          {h.atencion && <Atencion h={h} abrirEvidencia={abrirEvidencia} />}
        </div>
        {cuerpoDe(h) && (
          <div className="hb-pieza hb-pieza-detalle" style={colorDe(subgrupoDe(h))}>
            {cuerpoDe(h)}
          </div>
        )}
        <dl className="hal-celdas">
          {celdas.map(([dt, dd, nota]) => (
            <div key={dt} className="hal-celda">
              <dt>{dt}</dt>
              <dd>
                <span className="hal-celda-valor">{dd}</span>
                {nota && <span className="hal-celda-nota">{nota}</span>}
              </dd>
            </div>
          ))}
        </dl>

        {!h.caducado && modo === "corregir" && <Corregir h={h} guardar={(a) => void hacer(a)} cancelar={() => setModo("ver")} />}

        <section className="hal-seccion hal-zona" aria-labelledby={`${idOracion}-evidencia`}>
          <div className="hal-seccion-cabeza">
            <h3 id={`${idOracion}-evidencia`}>Evidencia ({h.evidencia.length})</h3>
            {piezas.length > 1 && (
              <button
                type="button"
                className="hal-enlace"
                onClick={() => setAbiertas(todasAbiertas ? new Set() : new Set(piezas.map((p) => p.llave)))}
              >
                {todasAbiertas ? "Plegar la evidencia" : "Desplegar la evidencia"}
              </button>
            )}
          </div>
          {piezas.length === 0 ? (
            <p className="aviso aviso-ambar hal-sin-evidencia">Sin evidencia: no puede pasar a revisado.</p>
          ) : (
            <ul className="hal-evidencia">
              {piezas.map((p, i) => (
                <Pieza
                  key={p.llave}
                  api={api}
                  id={`${idOracion}-pieza-${i}`}
                  referencia={p.referencia}
                  abierta={abiertas.has(p.llave)}
                  alternar={() => alternarPieza(p.llave)}
                  abrirEvidencia={abrirEvidencia}
                />
              ))}
            </ul>
          )}
        </section>

        <details className="hal-plegable">
          <summary>Base de cálculo</summary>
          <p>{h.base_calculo ?? "Sin base de cálculo registrada."}</p>
          {h.comparable !== null && <p className="terr-nota">Bases comparables entre actores: {h.comparable ? "sí" : "no"}.</p>}
        </details>

        <details className="hal-plegable">
          <summary>Reemplazos</summary>
          {h.reemplazado_por && (
            <p>
              Lo reemplazó{" "}
              <button type="button" className="hal-enlace" onClick={() => elegir(h.reemplazado_por ?? "")}>
                {h.reemplazado_por}
              </button>
              .
            </p>
          )}
          {h.rastro.length === 0 && !h.reemplazado_por && <p>No reemplaza a ningún hallazgo ni lo han reemplazado.</p>}
          {h.rastro.length > 0 && (
            <ol className="hal-rastro" aria-label="Hallazgos que reemplazó, del más reciente al más antiguo">
              {h.rastro.map((p) => (
                <li key={p.hallazgo_id}>
                  <button type="button" className="hal-enlace" onClick={() => elegir(p.hallazgo_id)}>
                    {p.hallazgo_id}
                  </button>{" "}
                  · {formatearFecha(p.fecha)} · {rotuloOrigen(p.origen)}
                  {p.motivo_caducidad && ` · ${rotuloMotivo(p.motivo_caducidad)}`}
                </li>
              ))}
            </ol>
          )}
        </details>
      </div>

      {modo !== "corregir" && (
        <footer className="hal-detalle-pie">
          {error && (
            <p className="aviso aviso-critico hal-error" role="alert">
              <span aria-hidden="true">✕</span> {error}
            </p>
          )}
          {h.caducado ? (
            <p className="terr-nota">Lo caducado queda como rastro: no se revisa, corrige, descarta ni reemplaza.</p>
          ) : (
            <>
              <p className="terr-nota">Revisa la oración contra su evidencia: solo lo revisado sale en un entregable (R7).</p>
              <div className="hal-acciones">
                {(h.estado !== "revisado" || h.atencion) && (
                  <button type="button" className="dis-boton" disabled={ocupado} onClick={() => setModo("revisar")}>
                    Revisar
                  </button>
                )}
                {h.estado !== "borrador" && (
                  <button type="button" className="dis-boton dis-boton-suave" disabled={ocupado} onClick={() => setModo("devolver")}>
                    Devolver a borradores
                  </button>
                )}
                <button type="button" className="dis-boton dis-boton-suave" disabled={ocupado} onClick={() => setModo("corregir")}>
                  Corregir
                </button>
                <button type="button" className="dis-boton dis-boton-suave" disabled={ocupado} onClick={() => setModo("reemplazar")}>
                  Reemplazar
                </button>
                {h.estado !== "descartado" && (
                  <button
                    type="button"
                    className="dis-boton dis-boton-suave hal-descartar"
                    disabled={ocupado}
                    onClick={() => setModo("descartar")}
                  >
                    Descartar
                  </button>
                )}
              </div>
            </>
          )}
        </footer>
      )}
      {modo === "corregir" && error && (
        <p className="aviso aviso-critico hal-error hal-error-suelto" role="alert">
          <span aria-hidden="true">✕</span> {error}
        </p>
      )}

      <Confirmar
        abierto={modo === "revisar"}
        cerrar={() => setModo("ver")}
        titulo="¿Marcar como revisado?"
        descripcion={
          companeros.length > 0
            ? `Revisaste la oración contra su evidencia. Se marcan también sus ${companeros.length} corridas anteriores, y podrá salir en un entregable. Se puede devolver a borradores.`
            : "Revisaste la oración contra su evidencia. Podrá salir en un entregable; se puede devolver a borradores."
        }
        accion="Marcar como revisado"
        confirmar={() => void hacer({ accion: "revisar" })}
      />
      <Confirmar
        abierto={modo === "devolver"}
        cerrar={() => setModo("ver")}
        titulo="¿Devolver a borradores?"
        descripcion="Deja de salir en los entregables hasta que lo vuelvas a revisar. Queda en la bitácora."
        accion="Devolver a borradores"
        confirmar={() => void hacer({ accion: "devolver" })}
      />
      <Confirmar
        abierto={modo === "descartar"}
        cerrar={() => setModo("ver")}
        titulo="¿Descartar este hallazgo?"
        descripcion="No saldrá en ningún entregable. Queda en la bitácora y se puede volver a revisar después."
        accion="Descartar"
        confirmar={() => void hacer({ accion: "descartar" })}
      />
      <Confirmar
        abierto={modo === "reemplazar"}
        cerrar={() => setModo("ver")}
        titulo="¿Reemplazar este hallazgo?"
        descripcion="El hallazgo que elijas toma su lugar y hereda su clave de regla; este caduca como reemplazado y queda en el rastro."
        accion="Reemplazar"
        listo={sustituto !== ""}
        confirmar={() => void hacer({ accion: "reemplazar", por: sustituto })}
      >
        {modo === "reemplazar" && <Sustitutos api={api} actual={h.hallazgo_id} elegido={sustituto} elegir={setSustituto} />}
      </Confirmar>
    </article>
  )
}

function PanelDetalle({ api, id, vuelta, ...resto }: Omit<PropsDetalle, "h"> & { id: string; vuelta: number }) {
  const lectura = useHallazgo(api, id, vuelta)
  if (lectura?.estado === "error")
    return (
      <div className="hal-vacio">
        <p className="aviso aviso-critico hal-error">No se pudo leer el hallazgo {id}.</p>
        <button type="button" className="dis-boton dis-boton-suave" onClick={resto.volver}>
          Volver a la lista
        </button>
      </div>
    )
  if (lectura?.estado !== "listo")
    return (
      <p className="texto-2 hal-vacio" role="status">
        Leyendo el hallazgo…
      </p>
    )
  return <Detalle key={`${lectura.datos.hallazgo_id}|${vuelta}`} api={api} h={lectura.datos} {...resto} />
}

// ----------------------------------------------------------------------------------------------- bandeja

interface Props {
  api: Api
  hayCampana: boolean
  navegar: (ruta: string) => void
}

export function Bandeja({ api, hayCampana, navegar }: Props) {
  const [estado, setEstado] = useState<EstadoBandeja>("borrador")
  const [caducados, setCaducados] = useState(false)
  const [vuelta, setVuelta] = useState(0)
  const [elegido, setElegido] = useState<string | null>(null)
  const [subgrupo, setSubgrupo] = useState<string | null>(null)
  const [cajon, setCajon] = useState(false)
  const [fichasFuera, setFichasFuera] = useState(false)
  const [marcados, setMarcados] = useState<Set<string>>(new Set())
  const [evidencia, setEvidencia] = useState<Referencia | null>(null)
  const [texto, setTexto] = useState("")
  const [confianza, setConfianza] = useState("")
  const fichas = useRef<HTMLElement | null>(null)
  const inicioLista = useRef<HTMLDivElement | null>(null)
  const lectura = useBandeja(api, hayCampana ? { estado, caducados } : null, vuelta)
  const bandeja = lectura?.estado === "listo" ? lectura.datos : null
  const hayBandeja = bandeja !== null

  // Al bajar y dejar atrás las fichas, aparece a la izquierda el botón que las abre en un cajón.
  useEffect(() => {
    const el = fichas.current
    if (!el || typeof IntersectionObserver === "undefined") return
    // Solo cuando quedaron arriba (ya se pasaron), no cuando todavía no se llega a ellas.
    const obs = new IntersectionObserver(([e]) => setFichasFuera(e !== undefined && !e.isIntersecting && e.boundingClientRect.top < 0))
    obs.observe(el)
    return () => obs.disconnect()
  }, [hayBandeja])

  // El detalle se cierra con Escape (si el visor de evidencia no está abierto encima).
  useEffect(() => {
    if (!elegido) return
    const tecla = (ev: KeyboardEvent) => {
      if (ev.key === "Escape" && !evidencia) setElegido(null)
    }
    window.addEventListener("keydown", tecla)
    return () => window.removeEventListener("keydown", tecla)
  }, [elegido, evidencia])

  const filtrando = texto.trim() !== "" || confianza !== ""
  const visibles = bandeja ? bandeja.hallazgos.filter((h) => coincide(h, texto, confianza)) : []
  // Las otras corridas de la tarjeta del elegido (alertas agrupadas por sujeto), sin revisar.
  const companeros = (() => {
    if (!elegido || !bandeja) return []
    const tarjeta = agruparTarjetas(bandeja.hallazgos.filter((h) => !h.caducado)).find((g) => g.some((h) => h.hallazgo_id === elegido))
    return (tarjeta ?? []).filter((h) => h.hallazgo_id !== elegido && h.estado !== "revisado").map((h) => h.hallazgo_id)
  })()

  const alternarEn = (conjunto: Set<string>, clave: string) => {
    const nuevo = new Set(conjunto)
    if (nuevo.has(clave)) nuevo.delete(clave)
    else nuevo.add(clave)
    return nuevo
  }
  const marcar = (id: string) => setMarcados(alternarEn(marcados, id))
  const quitarFiltros = () => {
    setTexto("")
    setConfianza("")
  }
  const elegirSubgrupo = (s: string | null) => {
    setSubgrupo(s)
    setCajon(false)
    // Si se eligió con la página ya abajo, se sube al principio de la lista (no se queda a media página).
    requestAnimationFrame(() => {
      const el = inicioLista.current
      if (el && el.getBoundingClientRect().top < 0) el.scrollIntoView({ block: "start" })
    })
  }

  return (
    <section className="hal hb" aria-label="Hallazgos">
      {!hayCampana ? (
        <p className="aviso aviso-ambar hal-aviso" role="status">
          <span aria-hidden="true">●</span> Elige una campaña activa para ver sus hallazgos.
        </p>
      ) : (
        <Tabs.Root
          className="hb-raiz"
          value={estado}
          onValueChange={(v) => {
            setEstado(v as EstadoBandeja)
            setElegido(null)
          }}
        >
          {bandeja && <Portada hallazgos={visibles} conteos={bandeja.conteos} elegir={setElegido} />}

          <div className="hb-herr">
            <div className="hb-herr-fila">
              <Tabs.List className="hb-pestanas" aria-label="Estado de los hallazgos">
                {PESTANAS.map((p) => (
                  <Tabs.Trigger key={p.estado} value={p.estado}>
                    {p.nombre}
                    {bandeja ? ` (${bandeja.conteos[p.estado]})` : ""}
                  </Tabs.Trigger>
                ))}
              </Tabs.List>
              {subgrupo !== null && (
                <span className="hb-sel-actual">
                  {nombreSubgrupo(subgrupo)}
                  <button type="button" className="hb-x" aria-label="Volver a la vista general" onClick={() => setSubgrupo(null)}>
                    ✕
                  </button>
                </span>
              )}
              {estado === "revisado" && (
                <button type="button" className="dis-boton" onClick={() => navegar(rutaEntregable({ tipo: "hallazgos", hallazgos: [...marcados] }))}>
                  Exportar revisados
                </button>
              )}
            </div>
            <div className="hb-herr-fila" role="search" aria-label="Buscar en los hallazgos">
              <label className="hb-buscar">
                <span className="sr-only">Buscar por texto, tipo o clave</span>
                <input
                  id="hal-buscar"
                  type="search"
                  value={texto}
                  placeholder="Buscar por texto, tipo, actor o clave (r-00175)"
                  autoComplete="off"
                  aria-label="Buscar por texto, tipo o clave"
                  onChange={(ev) => setTexto(ev.target.value)}
                />
              </label>
              <label>
                <span className="sr-only">Filtrar por confianza</span>
                <select id="hal-filtro-confianza" aria-label="Filtrar por confianza" value={confianza} onChange={(ev) => setConfianza(ev.target.value)}>
                  <option value="">Toda confianza</option>
                  {CONFIANZAS.map((c) => (
                    <option key={c} value={c}>
                      {rotuloConfianza(c)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="hb-caducados">
                <input type="checkbox" checked={caducados} onChange={(ev) => setCaducados(ev.target.checked)} /> Mostrar caducados
              </label>
              {bandeja && (
                <span className="hb-resumen-filtro" role="status">
                  {filtrando && (
                    <span>
                      Coinciden {visibles.length} de {bandeja.hallazgos.length} en esta pestaña.
                    </span>
                  )}{" "}
                  <span>{bandeja.conteos.caducados} caducados en la campaña</span>
                </span>
              )}
            </div>
            {estado === "revisado" && (
              <p className="hb-nota">Marca los que quieras exportar; si no marcas ninguno, salen todos los revisados y vigentes.</p>
            )}
          </div>

          {bandeja && (
            <section className="hb-fichas" aria-labelledby="hb-t-fichas" ref={fichas}>
              <div className="hb-fichas-cab">
                <h2 id="hb-t-fichas">Tipos de hallazgo</h2>
                <p>Elige un tipo para abrir solo ese. El número es de hallazgos en la pestaña actual.</p>
              </div>
              <Fichas hallazgos={visibles} actual={subgrupo} elegir={elegirSubgrupo} />
            </section>
          )}

          <div ref={inicioLista} className="hb-inicio-lista" />
          {PESTANAS.map((p) => (
            <Tabs.Content key={p.estado} value={p.estado} className="hal-contenido hb-contenido">
              {lectura?.estado === "error" && <p className="aviso aviso-critico hal-error">No se pudo leer la bandeja.</p>}
              {lectura?.estado === "cargando" && (
                <p className="texto-2 hal-vacio" role="status">
                  Leyendo los hallazgos…
                </p>
              )}
              {bandeja && (
                <Lista
                  hallazgos={visibles}
                  total={bandeja.hallazgos.length}
                  subgrupo={subgrupo}
                  filtrando={filtrando}
                  quitarFiltros={quitarFiltros}
                  elegirSubgrupo={elegirSubgrupo}
                  elegido={elegido}
                  elegir={setElegido}
                  marcados={p.estado === "revisado" ? marcados : null}
                  marcar={marcar}
                />
              )}
            </Tabs.Content>
          ))}
          <p className="hal-lista-pie hb-pie">
            Lo que producen las reglas y el paquete del discurso. Describen patrones agregados; nada sale de VETA sin la revisión de una
            persona (R7).
          </p>
        </Tabs.Root>
      )}

      {hayCampana && bandeja && (
        <button
          type="button"
          className="hb-flotante"
          data-visible={fichasFuera && !cajon ? "si" : "no"}
          aria-hidden={fichasFuera && !cajon ? undefined : true}
          tabIndex={fichasFuera && !cajon ? 0 : -1}
          onClick={() => setCajon(true)}
        >
          <span aria-hidden="true">☰</span> Tipos de hallazgo: {subgrupo === null ? "Vista general" : nombreSubgrupo(subgrupo)}
        </button>
      )}

      {elegido && (
        <>
          <div className="hb-velo" aria-hidden="true" onClick={() => setElegido(null)} />
          <div className="hal-detalle hb-detalle" role="dialog" aria-modal="false" aria-label="Detalle del hallazgo">
            <PanelDetalle
              api={api}
              id={elegido}
              vuelta={vuelta}
              companeros={companeros}
              hecho={(vigente) => {
                setElegido(vigente)
                setVuelta((v) => v + 1)
              }}
              elegir={setElegido}
              abrirEvidencia={setEvidencia}
              volver={() => setElegido(null)}
            />
          </div>
        </>
      )}

      <Dialog.Root open={cajon} onOpenChange={setCajon}>
        <Dialog.Portal>
          <Dialog.Overlay className="vis-fondo" />
          <Dialog.Content className="hb-cajon" aria-describedby={undefined}>
            <div className="hb-cajon-cabeza">
              <Dialog.Title>Tipos de hallazgo</Dialog.Title>
              <Dialog.Close className="dis-boton dis-boton-suave">Cerrar</Dialog.Close>
            </div>
            <Fichas hallazgos={visibles} actual={subgrupo} elegir={elegirSubgrupo} />
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
      {evidencia && (
        <VisorEvidencia
          key={`${evidencia.tipo}/${evidencia.clave}`}
          api={api}
          inicial={evidencia}
          cerrar={() => setEvidencia(null)}
          verFicha={(cvegeo) => navegar(`/territorial?ficha=${cvegeo}`)}
        />
      )}
    </section>
  )
}
