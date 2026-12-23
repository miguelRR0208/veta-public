/**
 * «Lo que se comenta» (UI-14, «Dolor y demanda», 3 dic 2026): el texto de lo que dice la gente en redes, por fuente
 * (grupo o página de Facebook). Lee `/api/demanda/redes`: solo citas verificadas contra su párrafo y ya anonimizadas
 * al importar (R5): nunca nombres de usuarios, ligas ni notas. Arriba las fuentes (con sus miembros o seguidores si
 * el título los trae), luego los filtros de municipio y tema y las citas de la más reciente a la más antigua, de 10
 * en 10. Respeta el periodo y «Quién lo dice» de la pantalla. Muestra lo que se comenta, no cuánta gente lo piensa
 * (R10, R11): VETA informa, no sugiere.
 */
import { type ReactNode, useEffect, useId, useState } from "react"

import type { crearCliente, Esquemas } from "../api/cliente"
import { formatearFecha } from "../territorial/formato"
import "./citas-redes.css"

type Api = ReturnType<typeof crearCliente>
export type LoQueSeComenta = Esquemas["LoQueSeComentaSalida"]
export type FuenteRedes = Esquemas["FuenteRedesSalida"]
export type CitaRedes = Esquemas["CitaRedesSalida"]

export const CITAS_POR_PAGINA = 10
export const LARGO_CITA = 280
export const NOTA_CITAS_REDES =
  "Publicaciones públicas de grupos y páginas de Facebook, anonimizadas. Muestra lo que se comenta, no cuánta gente lo piensa."

const numero = new Intl.NumberFormat("es-MX")

/** El texto hasta `largo` caracteres, cortado en un espacio y con «…»; entero si cabe. */
export function recortar(texto: string, largo = LARGO_CITA): { texto: string; recortado: boolean } {
  const limpio = texto.trim()
  if (limpio.length <= largo) return { texto: limpio, recortado: false }
  const corte = limpio.slice(0, largo)
  const espacio = corte.lastIndexOf(" ")
  return { texto: `${(espacio > largo * 0.6 ? corte.slice(0, espacio) : corte).trimEnd()}…`, recortado: true }
}

/** «13,000 miembros» o «380,000 seguidores»; null si el título no trae la cifra. */
export function textoTamano(f: Pick<FuenteRedes, "tamano" | "unidad">): string | null {
  if (f.tamano === null || !f.unidad) return null
  return `${numero.format(f.tamano)} ${f.unidad}`
}

/** «Grupo», «Página» o «Sin identificar». */
export function textoClaseFuente(clase: string | null): string {
  if (clase === "grupo") return "Grupo"
  if (clase === "página" || clase === "pagina") return "Página"
  return "Sin identificar"
}

/** «Facebook, grupo «X»», «Facebook, página «X»» o el nombre tal cual si no se identificó. */
export function textoFuenteCita(c: Pick<CitaRedes, "fuente_nombre" | "fuente_clase">): string {
  if (c.fuente_clase === "grupo") return `Facebook, grupo «${c.fuente_nombre}»`
  if (c.fuente_clase === "página" || c.fuente_clase === "pagina") return `Facebook, página «${c.fuente_nombre}»`
  return c.fuente_nombre
}

const NOMBRE_CLASE: Record<string, string> = {
  queja: "Queja",
  peticion: "Petición",
  problema_reportado: "Problema reportado",
}
const NOMBRE_TONO_CITA: Record<string, string> = {
  favorable: "favorable",
  desfavorable: "desfavorable",
  mixto: "mixta",
}

/** «Queja», «Petición», «Problema reportado» o «Percepción desfavorable». */
export function textoClaseCita(c: Pick<CitaRedes, "clase" | "tono">): string {
  if (c.clase === "percepcion") return c.tono ? `Percepción ${NOMBRE_TONO_CITA[c.tono] ?? c.tono}` : "Percepción"
  return NOMBRE_CLASE[c.clase] ?? c.clase
}

const contar = (n: number, uno: string, varios: string) => `${numero.format(n)} ${n === 1 ? uno : varios}`

function municipiosFuente(f: FuenteRedes): string {
  const nombres = f.municipios.map((m) => m.municipio).sort((a, b) => a.localeCompare(b, "es"))
  if (nombres.length === 0) return "Estatal"
  return nombres.length <= 2 ? nombres.join(", ") : `${nombres.slice(0, 2).join(", ")} y ${nombres.length - 2} más`
}

interface Filtros {
  meses: number
  quien: string
  fuente: string | null
  municipio: string | null
  tema: string | null
}

/** `despuesDe` es el cursor `siguiente` de la página anterior: así no se repite ni se salta nada si llegan
 * publicaciones nuevas mientras se lee. */
function consulta(f: Filtros, despuesDe: string | null) {
  return {
    meses: f.meses,
    ...(f.quien === "todos" ? {} : { quien: f.quien }),
    ...(f.fuente ? { fuente: f.fuente } : {}),
    ...(f.municipio ? { municipio: f.municipio } : {}),
    ...(f.tema ? { tema: f.tema } : {}),
    ...(despuesDe ? { despues_de: despuesDe } : {}),
    limite: CITAS_POR_PAGINA,
  }
}

/** La última lectura buena (se sigue mostrando mientras llega la de otros filtros: los selectores no se desmontan). */
interface Listo {
  clave: string
  datos: LoQueSeComenta
  citas: CitaRedes[]
}

function Cita({ c }: { c: CitaRedes }) {
  const [abierta, setAbierta] = useState(false)
  const id = useId()
  const { texto, recortado } = recortar(c.texto)
  return (
    <li>
      <article className="cr-cita" aria-label={`${textoClaseCita(c)}: ${c.asunto}`}>
        <p className="cr-cita-marcas">
          <span className={`cr-clase cr-clase-${c.clase === "percepcion" ? `tono-${c.tono ?? "sin"}` : "demanda"}`}>
            {textoClaseCita(c)}
          </span>
          {c.sobre && <span className="cr-sobre">sobre {c.sobre}</span>}
        </p>
        <blockquote className="cr-texto" id={id}>
          «{abierta || !recortado ? c.texto.trim() : texto}»
        </blockquote>
        {recortado && (
          <button type="button" className="cr-expandir" aria-expanded={abierta} aria-controls={id} onClick={() => setAbierta((a) => !a)}>
            {abierta ? "Ver menos" : "Ver la cita completa"}
          </button>
        )}
        <dl className="cr-datos">
          <div>
            <dt>Problema</dt>
            <dd>{c.asunto || "Sin asunto"}</dd>
          </div>
          <div>
            <dt>Tema</dt>
            <dd>{c.tema_nombre}</dd>
          </div>
          <div>
            <dt>Municipio</dt>
            <dd>{c.municipio ?? "Estatal"}</dd>
          </div>
          <div>
            <dt>Fecha</dt>
            <dd>{formatearFecha(c.fecha)}</dd>
          </div>
          <div className="cr-dato-fuente">
            <dt>Fuente</dt>
            <dd>{textoFuenteCita(c)}</dd>
          </div>
        </dl>
      </article>
    </li>
  )
}

function BotonFuente({ activa, elegir, children }: { activa: boolean; elegir: () => void; children: ReactNode }) {
  return (
    <button type="button" className="cr-fuente" aria-pressed={activa} onClick={elegir}>
      {children}
    </button>
  )
}

interface Props {
  api: Api
  /** El periodo de la pantalla (meses; 0 = todo). */
  meses: number
  /** «Quién lo dice» de la pantalla. */
  quien?: string
}

/** «Lo que se comenta»: citas de redes por grupo o página, con filtros de municipio y tema y «Ver más». */
export function CitasRedes({ api, meses, quien = "todos" }: Props) {
  const [fuente, setFuente] = useState<string | null>(null)
  const [municipio, setMunicipio] = useState<string | null>(null)
  const [tema, setTema] = useState<string | null>(null)
  const [listo, setListo] = useState<Listo | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [leyendoMas, setLeyendoMas] = useState(false)
  const idTitulo = useId()
  const idMunicipio = useId()
  const idTema = useId()
  const filtros: Filtros = { meses, quien, fuente, municipio, tema }
  const clave = JSON.stringify(filtros)

  useEffect(() => {
    let vigente = true
    api
      .GET("/api/demanda/redes", { params: { query: consulta(JSON.parse(clave) as Filtros, null) } })
      .then(({ data }) => {
        if (!vigente) return
        if (data) setListo({ clave, datos: data, citas: data.citas })
        else setError(clave)
      })
      .catch(() => vigente && setError(clave))
    return () => {
      vigente = false
    }
  }, [api, clave])

  const conError = error === clave
  const cargando = listo?.clave !== clave && !conError
  // Mientras llega la lectura de otros filtros se queda la anterior (sin desmontar los selectores).
  const actual = listo && !conError ? listo : null
  const datos = actual?.datos ?? null

  const verMas = () => {
    if (!actual || cargando || actual.datos.siguiente === null) return
    const previa = actual
    setLeyendoMas(true)
    api
      .GET("/api/demanda/redes", { params: { query: consulta(filtros, previa.datos.siguiente) } })
      .then(({ data }) => {
        if (!data) return
        setListo((l) => (l && l.clave === previa.clave ? { ...l, datos: data, citas: [...l.citas, ...data.citas] } : l))
      })
      .catch(() => undefined)
      .finally(() => setLeyendoMas(false))
  }

  const elegida = datos?.fuentes.find((f) => f.clave === fuente) ?? null
  const quedan = actual ? Math.max(actual.datos.total - actual.citas.length, 0) : 0

  return (
    <section className="dem-bloque cr" aria-labelledby={idTitulo} aria-busy={cargando}>
      <h2 id={idTitulo}>Lo que se comenta</h2>
      <p className="cr-nota" role="note">
        <span aria-hidden="true">ⓘ</span> {datos?.nota ?? NOTA_CITAS_REDES}
      </p>

      {conError && (
        <p className="cr-error" role="alert">
          No se pudo leer lo que se comenta en redes.
        </p>
      )}
      {cargando && !datos && (
        <p className="dem-sub" role="status">
          Leyendo lo que se comenta…
        </p>
      )}

      {datos && (
        <>
          <div className="cr-filtros">
            <div className="cr-filtro">
              <label htmlFor={idMunicipio}>Municipio</label>
              <select id={idMunicipio} value={municipio ?? ""} onChange={(e) => setMunicipio(e.target.value || null)}>
                <option value="">Todos los municipios</option>
                {datos.municipios.map((m) => (
                  <option key={m.clave} value={m.clave}>
                    {m.nombre}
                  </option>
                ))}
              </select>
            </div>
            <div className="cr-filtro">
              <label htmlFor={idTema}>Tema</label>
              <select id={idTema} value={tema ?? ""} onChange={(e) => setTema(e.target.value || null)}>
                <option value="">Todos los temas</option>
                {datos.temas.map((t) => (
                  <option key={t.clave} value={t.clave}>
                    {t.nombre}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {datos.fuentes.length === 0 ? (
            <p className="dem-sin">No hay citas verificadas de redes con estos filtros en el periodo.</p>
          ) : (
            <>
              <h3 className="cr-subtitulo">Fuentes</h3>
              {/* En el teléfono es un carrusel que se desplaza a lo ancho (citas-redes.css). */}
              <div className="cr-fuentes" role="group" aria-label="Fuente de redes">
                  <BotonFuente activa={fuente === null} elegir={() => setFuente(null)}>
                    <span className="cr-fuente-nombre">Todas las fuentes</span>
                    <span className="cr-fuente-dato">
                      {contar(datos.fuentes.length, "fuente", "fuentes")}, las citas más recientes
                    </span>
                  </BotonFuente>
                  {datos.fuentes.map((f) => {
                    const tamano = textoTamano(f)
                    return (
                      <BotonFuente key={f.clave} activa={fuente === f.clave} elegir={() => setFuente(f.clave)}>
                        <span className="cr-fuente-nombre">{f.nombre}</span>
                        <span className="cr-fuente-dato">
                          {textoClaseFuente(f.clase)}
                          {tamano && `, ${tamano}`}
                        </span>
                        <span className="cr-fuente-dato">{municipiosFuente(f)}</span>
                        <span className="cr-fuente-dato">
                          {contar(f.publicaciones, "publicación", "publicaciones")}, {contar(f.citas, "cita", "citas")}
                        </span>
                      </BotonFuente>
                    )
                  })}
              </div>
            </>
          )}

          {fuente !== null && elegida === null && datos.fuentes.length > 0 && (
            <p className="dem-sin">Esta fuente no tiene citas con estos filtros en el periodo.</p>
          )}

          {actual && actual.citas.length > 0 && (
            <>
              <h3 className="cr-subtitulo">
                {elegida ? `Lo que se comenta en ${elegida.nombre}` : "Las citas más recientes de todas las fuentes"}
              </h3>
              <p className="dem-sub" aria-live="polite">
                {contar(actual.citas.length, "cita", "citas")} de {numero.format(actual.datos.total)}, de la más reciente a la
                más antigua.
              </p>
              <ol className="cr-citas">
                {actual.citas.map((c) => (
                  <Cita key={c.id} c={c} />
                ))}
              </ol>
              {actual.datos.siguiente !== null && (
                <button type="button" className="dem-mas" onClick={verMas} disabled={leyendoMas}>
                  {leyendoMas ? "Leyendo…" : `Ver más citas (quedan ${numero.format(quedan)})`}
                </button>
              )}
            </>
          )}
        </>
      )}
    </section>
  )
}
