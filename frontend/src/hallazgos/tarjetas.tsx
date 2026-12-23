/**
 * Tarjetas de la bandeja por regla (rediseño del 8 dic 2026; maqueta aprobada
 * `Diseño/maqueta-hallazgos/hallazgos-v2.html`, con su lenguaje visual: el de «Mi estado»).
 *
 * La regla decide la forma de la tarjeta y el hallazgo solo pone los datos (`datos`, que guarda cada regla):
 * el registro `REGLAS` dice a qué familia y subgrupo va cada regla y qué piezas usa. Las piezas no saben de
 * reglas: comparativa, línea de tiempo, columnas de actores, extremos, barras por encuesta y serie. Una regla
 * nueva solo se declara aquí. Lo que no tiene `datos` (de persona, del paquete o de antes del rediseño) se
 * queda con la oración: ninguna pieza inventa un número (R11).
 */
import type { CSSProperties, ReactNode } from "react"

import { formatearFecha } from "../discurso/Piezas"
import type { HallazgoResumen } from "./datos"

type Datos = Record<string, unknown>

// ------------------------------------------------------------------------------------------- familias

export interface Familia {
  clave: string
  nombre: string
  color: string
}

export const FAMILIAS: Familia[] = [
  { clave: "humano", nombre: "Criterio humano", color: "#5B6B80" },
  { clave: "discurso", nombre: "Discurso", color: "#C27A12" },
  { clave: "escucha", nombre: "Lo que pide la gente", color: "#6B4C9A" },
  { clave: "encuestas", nombre: "Encuestas", color: "#2B6CB0" },
  { clave: "territorio", nombre: "Territorio", color: "#005A36" },
  { clave: "gira", nombre: "Gira y gestión", color: "#A01B44" },
]

export interface Subgrupo {
  clave: string
  nombre: string
  familia: string
  /** Glifo del ícono (texto, no imagen) y qué describe el tipo, para la fila y el encabezado. */
  icono: string
  ayuda: string
}

export const SUBGRUPOS: Subgrupo[] = [
  { clave: "humano", nombre: "Escritos por una persona o del paquete", familia: "humano", icono: "✎",
    ayuda: "Interpretaciones con criterio: quién llegó primero, riesgos, oportunidades. Ninguna regla las vuelve a revisar: VETA las marca si llega información nueva." },
  { clave: "alertas", nombre: "Alertas", familia: "discurso", icono: "↗",
    ayuda: "Un actor, un tema o un municipio que subió al doble o más de su promedio de semanas anteriores." },
  { clave: "ataques", nombre: "Ataques", familia: "discurso", icono: "➜",
    ayuda: "Ataques nuevos (no lo había atacado en los 90 días anteriores) e intensificados (lo atacó más que de costumbre en una semana)." },
  { clave: "cifras", nombre: "Cifras que no cuadran", familia: "discurso", icono: "≠",
    ayuda: "Cifras de un actor que no coinciden entre sí en el mismo periodo o con la cifra oficial, y cifras que cambiaron con el tiempo." },
  { clave: "temas", nombre: "Temas", familia: "discurso", icono: "◎",
    ayuda: "Temas disputados (varios proponen), exclusivos (solo uno habla), vacíos (se habla, nadie propone), los que un rival le disputa al candidato y los que un actor no toca." },
  { clave: "propuestas", nombre: "Contraste de propuestas", familia: "discurso", icono: "⇄",
    ayuda: "En un tema, lo más concreto que propone cada lado." },
  { clave: "dolor", nombre: "Lo que nadie atiende", familia: "escucha", icono: "◌",
    ayuda: "Asuntos de la demanda de los que ningún contendiente habla, que aparecen casi todos los meses o que crecen en proporción. Señal de quien publica, no encuesta." },
  { clave: "discurso_demanda", nombre: "Discurso contra demanda", familia: "escucha", icono: "⇆",
    ayuda: "En un municipio que un contendiente nombra seguido, de qué habla él y qué pide la gente." },
  { clave: "percepcion", nombre: "Lo que se dice de cada actor", familia: "escucha", icono: "❝",
    ayuda: "Cuántos juicios son favorables, desfavorables o mixtos y quién los expresa. Describe quién publica, no lo que piensa la población." },
  { clave: "candidato_partido", nombre: "Candidato contra partido", familia: "encuestas", icono: "%",
    ayuda: "En la misma encuesta, el candidato contra la preferencia por su partido o coalición, por encima del margen publicado." },
  { clave: "casas", nombre: "Casas que no coinciden", familia: "encuestas", icono: "≷",
    ayuda: "En la encuesta más reciente de cada casa, quién va primero en cada escenario, solo si su ventaja supera el margen publicado." },
  { clave: "tendencia_casa", nombre: "Tendencia en la misma casa", familia: "encuestas", icono: "↝",
    ayuda: "La misma casa y el mismo escenario en al menos tres entregas: quién cambia más que el margen publicado de la primera a la última." },
  { clave: "extremos", nombre: "Extremos estatales", familia: "territorio", icono: "⇅",
    ayuda: "Los municipios en los primeros o los últimos lugares del estado en un indicador oficial." },
  { clave: "cambios", nombre: "Cambios fuertes", familia: "territorio", icono: "Δ",
    ayuda: "Los municipios que más cambiaron entre una versión del dato y la siguiente." },
  { clave: "titulares", nombre: "Cifras titulares", familia: "territorio", icono: "#",
    ayuda: "La cifra oficial lista para citar de un tema en un municipio, revisada por una persona." },
  { clave: "demanda", nombre: "Coincidencia de demanda", familia: "territorio", icono: "◍",
    ayuda: "Donde lo que pide la gente coincide con un indicador desfavorable. Coincidencia, no causa." },
  { clave: "prioritarios", nombre: "Prioritarios sin atención", familia: "gira", icono: "⌖",
    ayuda: "Municipios prioritarios del índice de la campaña sin visita publicada del candidato." },
]

export const familiaDe = (subgrupo: string): Familia =>
  FAMILIAS.find((f) => f.clave === SUBGRUPOS.find((g) => g.clave === subgrupo)?.familia) ?? (FAMILIAS[0] as Familia)

/** El color del tipo, para las franjas y los acentos (variable `--tc`, como en la maqueta). */
export const colorDe = (subgrupo: string): CSSProperties => ({ "--tc": familiaDe(subgrupo).color }) as CSSProperties

// ------------------------------------------------------------------------------------- lectura segura

const texto = (x: unknown): string => (typeof x === "string" ? x : typeof x === "number" ? String(x) : "")
const numero = (x: unknown): number | null => (typeof x === "number" && Number.isFinite(x) ? x : null)
const lista = (x: unknown): Datos[] => (Array.isArray(x) ? x.filter((y): y is Datos => typeof y === "object" && y !== null) : [])
const cifra = (x: number | null): string => (x === null ? "—" : x.toLocaleString("es-MX", { maximumFractionDigits: 1 }))
const fecha = (x: unknown): string => (typeof x === "string" && x ? formatearFecha(x) : "sin fecha")
const anio = (x: unknown): string => (typeof x === "string" && x.length >= 4 ? x.slice(0, 4) : "—")

// --------------------------------------------------------------------------------------------- piezas

interface Lado {
  rotulo: string
  valor: string
  unidad?: string
  nota?: string
  oficial?: boolean
}

/** Dos cifras grandes lado a lado: la de la izquierda es la del hallazgo. */
export function Comparativa({ a, b, signo = "contra" }: { a: Lado; b: Lado; signo?: string }) {
  const lado = (x: Lado, fuerte: boolean) => (
    <div className={`hb-lado${fuerte ? " hb-fuerte" : ""}${x.oficial ? " hb-oficial" : ""}`}>
      <span className="hb-et">{x.rotulo}</span>
      <span className={`hb-v${x.valor.length > 9 ? " hb-v-txt" : ""}`}>
        {x.valor}
        {x.unidad && <small>{x.unidad}</small>}
      </span>
      {x.nota && <span className="hb-d">{x.nota}</span>}
    </div>
  )
  return (
    <div className="hb-vs">
      {lado(a, true)}
      <span className="hb-contra">{signo}</span>
      {lado(b, false)}
    </div>
  )
}

interface Hito {
  quien: string
  fecha: string | null
  que: string
  referencia?: string
}

/** Línea de tiempo vertical, para cualquier número de hitos; sin fecha va al final y nadie es «primero». */
export function LineaTiempo({ hitos, base }: { hitos: Hito[]; base?: string }) {
  const con = hitos.filter((x) => x.fecha).sort((x, y) => (x.fecha ?? "").localeCompare(y.fecha ?? ""))
  const sin = hitos.filter((x) => !x.fecha)
  const hayPrimero = con.length > 1
  return (
    <div>
      <ol className="hb-lt" aria-label="Línea de tiempo, de lo más antiguo a lo más reciente">
        {[...con, ...sin].map((x, i) => {
          const primero = hayPrimero && i === 0
          return (
            <li key={`${x.quien}-${i}`} className={primero ? "hb-primero" : x.fecha ? "" : "hb-sin"}>
              <span className="hb-fe">
                {x.fecha ? anio(x.fecha) : "Sin fecha"}
                {x.fecha && <small>{fecha(x.fecha)}</small>}
              </span>
              <span className="hb-eje" aria-hidden="true">
                <i />
              </span>
              <span className="hb-cu">
                <span className="hb-quien">
                  {x.quien}
                  {primero && <span className="hb-primero-et">primero</span>}
                </span>
                <span className="hb-que">{x.que}</span>
                {x.referencia && <span className="hb-ref">{x.referencia}</span>}
              </span>
            </li>
          )
        })}
      </ol>
      {base && <p className="hb-base">{base}</p>}
    </div>
  )
}

/** Los contendientes en columnas: quién propone, quién solo habla y quién no tiene nada (forma y texto). */
export function Actores({ actores }: { actores: { nombre: string; estado: "propone" | "habla" | "sin"; candidato?: boolean }[] }) {
  const marca = { propone: "●", habla: "◐", sin: "○" }
  const rotulo = { propone: "Propone", habla: "Solo habla", sin: "Sin afirmaciones" }
  return (
    <div className="hb-actores" role="list" aria-label="Contendientes">
      {actores.map((a) => (
        <div key={a.nombre} role="listitem" className={`hb-actor hb-actor-${a.estado}${a.candidato ? " hb-cand" : ""}`}>
          <span className="hb-m" aria-hidden="true">
            {marca[a.estado]}
          </span>
          <b>{a.nombre}</b>
          <span className="hb-st">{rotulo[a.estado]}</span>
        </div>
      ))}
    </div>
  )
}

/** Los municipios de un extremo con su lugar y su valor, y el valor estatal como referencia. */
export function Extremos({ d }: { d: Datos }) {
  const unidad = texto(d.unidad)
  const mejores = d.altos === true ? "Los valores más altos" : d.altos === false ? "Los valores más bajos" : "Los municipios"
  return (
    <div className="hb-extremos">
      <div className="hb-col">
        <h4>
          <span aria-hidden="true">{d.lado === "ultimos" ? "▼" : "▲"}</span> {mejores}
        </h4>
        <ol>
          {lista(d.municipios).map((m) => (
            <li key={texto(m.cvegeo)}>
              <span className="hb-lg">{texto(m.lugar)}.º</span>
              <span>{texto(m.municipio)}</span>
              <b>
                {cifra(numero(m.valor))} {unidad}
              </b>
            </li>
          ))}
        </ol>
      </div>
      <div className="hb-col hb-col-ref">
        <h4>Valor estatal</h4>
        <p className="hb-v">
          {cifra(numero(d.estatal))}
          <small>{unidad}</small>
        </p>
        <p className="hb-d">
          {texto(d.indicador)} · {texto(d.periodo)}
        </p>
      </div>
    </div>
  )
}

/** Barras horizontales, cada una con su rótulo y su valor (en texto, no solo el largo). */
function Barras({ filas }: { filas: { rotulo: string; valor: number | null; clase: string; texto?: string }[] }) {
  const tope = Math.max(1, ...filas.map((f) => Math.abs(f.valor ?? 0)))
  return (
    <div className="hb-barras">
      {filas.map((f, i) => (
        <div key={`${f.rotulo}-${i}`} className="hb-r">
          <span className="hb-l">{f.rotulo}</span>
          <span className="hb-pista">
            <i className={f.clase} style={{ width: `${(Math.abs(f.valor ?? 0) / tope) * 100}%` }} />
          </span>
          <span className="hb-val">{f.texto ?? cifra(f.valor)}</span>
        </div>
      ))}
    </div>
  )
}

/** Dos listas lado a lado con su conteo (discurso contra demanda). */
function DosListas({ a, b }: { a: { titulo: string; filas: Datos[] }; b: { titulo: string; filas: Datos[] } }) {
  const columna = (c: { titulo: string; filas: Datos[] }) => (
    <div className="hb-columna">
      <span className="hb-et">{c.titulo}</span>
      <ol>
        {c.filas.map((f) => (
          <li key={texto(f.tema)}>
            {texto(f.tema)} <span className="hb-d">({cifra(numero(f.n))})</span>
          </li>
        ))}
      </ol>
    </div>
  )
  return (
    <div className="hb-dos-listas">
      {columna(a)}
      {columna(b)}
    </div>
  )
}

const MESES_CORTOS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
const mesCorto = (x: unknown): string => {
  const [a, m] = texto(x).split("-")
  return a && m ? `${MESES_CORTOS[Number(m) - 1] ?? m} ${a.slice(2)}` : texto(x)
}

// ------------------------------------------------------------------------------------- por regla

type Pieza = (d: Datos, h: HallazgoResumen) => ReactNode

interface Regla {
  subgrupo: string
  cuerpo: Pieza
}

const estadoActor = (a: Datos): "propone" | "habla" | "sin" => (a.propone === true ? "propone" : a.habla === true ? "habla" : "sin")

const ORIGEN_PRIMERA: Record<string, string> = {
  propuesta: "propuesta",
  afirmacion: "afirmación de propuesta",
  trayectoria: "registro legislativo",
}

/** R-03: cuánto habla del tema el rival contra el candidato en la ventana, y por qué el tema era del candidato. */
function Disputa({ x }: { x: Datos }) {
  const antecedente =
    x.motivo === "antes"
      ? `Antes de la ventana: ${texto(x.candidato)} ${cifra(numero(x.antes_candidato))}, ${texto(x.rival)} ${cifra(numero(x.antes_rival))} afirmaciones.`
      : `${x.motivo === "solo_el" ? "Solo lo ha propuesto" : "Lo propuso primero"} ${texto(x.candidato)}: ${ORIGEN_PRIMERA[texto(x.primera_origen)] ?? "registro"} del ${fecha(x.primera)}${x.primera_clave ? ` (${texto(x.primera_clave)})` : ""}.`
  return (
    <>
      <Comparativa
        a={{ rotulo: texto(x.rival), valor: cifra(numero(x.n_rival)), unidad: "afirmaciones", nota: `desde el ${fecha(x.desde)}` }}
        b={{ rotulo: texto(x.candidato), valor: cifra(numero(x.n_candidato)), unidad: "afirmaciones" }}
      />
      <p className="hb-lectura">{antecedente}</p>
    </>
  )
}

const temas: Pieza = (d) => (
  <Actores actores={lista(d.actores).map((a) => ({ nombre: texto(a.nombre), estado: estadoActor(a), candidato: a.candidato === true }))} />
)

/** Cómo se lee un ataque nuevo: vuelve tras un tiempo, primero que registran los datos o primero de verdad. */
function lecturaAtaque(d: Datos): { etiqueta: string; tenue: boolean } {
  const anterior = texto(d.ataque_anterior)
  if (anterior) {
    const dias = Math.round((Date.parse(texto(d.fecha)) - Date.parse(anterior)) / 86_400_000)
    return { etiqueta: `Volvió a atacarlo tras ${dias.toLocaleString("es-MX")} días`, tenue: false }
  }
  if (d.completo === false) return { etiqueta: "Primer ataque registrado (sus datos empiezan hace poco)", tenue: true }
  return { etiqueta: "Primer ataque en los datos", tenue: false }
}

function Flujo({ d }: { d: Datos }) {
  return (
    <div className="hb-flujo">
      <span className="hb-caja">
        <small>Ataca</small>
        {texto(d.actor)}
      </span>
      <span className="hb-flecha" aria-hidden="true">
        ➜
      </span>
      <span className="hb-caja">
        <small>Blanco</small>
        {texto(d.blanco_nombre)}
      </span>
    </div>
  )
}

const CONCRECION: Record<string, string> = {
  idea_general: "Idea general",
  propuesta: "Propuesta",
  compromiso_cifra_fecha: "Compromiso con cifra y fecha",
}

/** Lo que propone cada uno en el tema, en columnas, para ver qué ideas chocan (sin interpretarlas). */
function LadoALado({ lados }: { lados: Datos[] }) {
  return (
    <div className="hb-lados" role="list" aria-label="Lo que propone cada uno">
      {lados.map((l) => {
        const ps = lista(l.propuestas)
        const total = numero(l.total) ?? ps.length
        return (
          <div key={texto(l.nombre)} role="listitem" className={`hb-lado-col${l.candidato === true ? " hb-cand" : ""}`}>
            <b>{texto(l.nombre)}</b>
            <ul>
              {ps.map((p) => (
                <li key={texto(p.clave)}>
                  {texto(p.texto) || texto(p.clave)}
                  {texto(p.concrecion) && <small>{CONCRECION[texto(p.concrecion)] ?? texto(p.concrecion)}</small>}
                </li>
              ))}
            </ul>
            {total > ps.length && <small className="hb-mas">y {total - ps.length} más</small>}
          </div>
        )
      })}
    </div>
  )
}

const REGLAS: Record<string, Regla> = {
  alerta: {
    subgrupo: "alertas",
    cuerpo: (d) => (
      <Comparativa
        a={{
          rotulo: `${fecha(d.inicio)} – ${fecha(d.fin)}`,
          valor: cifra(numero(d.conteo)),
          unidad: "afirmaciones",
          nota: numero(d.medio_propio) ? `${texto(d.medio_propio)} de medio propio` : undefined,
        }}
        b={{ rotulo: "Promedio anterior", valor: cifra(numero(d.promedio)), unidad: "por periodo" }}
      />
    ),
  },
  ataque_nuevo: {
    subgrupo: "ataques",
    cuerpo: (d) => {
      const { etiqueta, tenue } = lecturaAtaque(d)
      return (
        <div className={tenue ? "hb-tenue" : undefined}>
          <p className="hb-lectura">{etiqueta}</p>
          <Flujo d={d} />
          <p className="hb-base">
            {fecha(d.fecha)}
            {d.ataque_anterior ? ` · ataque anterior al mismo blanco: ${fecha(d.ataque_anterior)}` : " · sin ataque anterior en los datos"}
            {d.completo === false ? ` · los datos del actor empiezan el ${fecha(d.datos_desde)}` : ""}
          </p>
        </div>
      )
    },
  },
  ataque_intensificado: {
    subgrupo: "ataques",
    cuerpo: (d) => {
      const previos = (Array.isArray(d.previos) ? d.previos : []).map((x) => numero(x))
      return (
        <div className={d.completo === false ? "hb-tenue" : undefined}>
          <Flujo d={d} />
          <Barras
            filas={[
              ...previos.map((v, i) => ({
                rotulo: `${previos.length - i} ${previos.length - i === 1 ? "semana" : "semanas"} antes`,
                valor: v,
                clase: "hb-f-serie",
                texto: cifra(v),
              })),
              { rotulo: `${fecha(d.inicio)} – ${fecha(d.fin)}`, valor: numero(d.conteo), clase: "hb-f-dicho", texto: `${cifra(numero(d.conteo))} ataques` },
            ]}
          />
          <p className="hb-base">
            Promedio anterior: {cifra(numero(d.promedio))} por semana
            {numero(d.medio_propio) ? ` · ${texto(d.medio_propio)} de medio propio` : ""}
            {d.completo === false ? ` · los datos del actor empiezan el ${fecha(d.datos_desde)}` : ""}
          </p>
        </div>
      )
    },
  },
  inconsistencia: {
    subgrupo: "cifras",
    cuerpo: (d) => {
      const cifras = lista(d.cifras)
      const oficial = cifras.find((c) => numero(c.valor_oficial) !== null)
      const dicho = (c: Datos) =>
        `${cifra(numero(c.valor))}${numero(c.valor_maximo) !== null ? `–${cifra(numero(c.valor_maximo))}` : ""}`
      if (oficial && cifras.length === 1)
        return (
          <Comparativa
            a={{ rotulo: `Dijo · ${fecha(oficial.fecha)}`, valor: dicho(oficial), unidad: texto(oficial.unidad) }}
            b={{ rotulo: "Cifra oficial", valor: cifra(numero(oficial.valor_oficial)), nota: texto(oficial.fuente_oficial), oficial: true }}
          />
        )
      return (
        <>
          <Barras
            filas={cifras.map((c, i) => ({
              rotulo: texto(c.periodo) || fecha(c.fecha),
              valor: numero(c.valor),
              clase: i === cifras.length - 1 ? "hb-f-dicho" : "hb-f-serie",
              texto: `${dicho(c)} ${texto(c.unidad)}`.trim(),
            }))}
          />
          {oficial && (
            <p className="hb-base">
              Cifra oficial: <b>{cifra(numero(oficial.valor_oficial))}</b> ({texto(oficial.fuente_oficial)})
            </p>
          )}
        </>
      )
    },
  },
  cambio_de_cifra: {
    subgrupo: "cifras",
    cuerpo: (d) => {
      const dicho = (c: Datos) =>
        `${cifra(numero(c.valor))}${numero(c.valor_maximo) !== null ? `–${cifra(numero(c.valor_maximo))}` : ""}`
      return (
        <>
          <Barras
            filas={lista(d.cifras).map((c) => ({
              rotulo: texto(c.periodo) || "Sin periodo",
              valor: numero(c.valor),
              clase: "hb-f-serie",
              texto: `${dicho(c)} ${texto(c.unidad)}`.trim(),
            }))}
          />
          <p className="hb-base">Cada barra es el periodo que citó, en el orden en que lo publicó. Entre periodos no se contradice.</p>
        </>
      )
    },
  },
  tema_vacio: { subgrupo: "temas", cuerpo: temas },
  tema_exclusivo: { subgrupo: "temas", cuerpo: temas },
  tema_disputado: {
    subgrupo: "temas",
    cuerpo: (d) => (
      <>
        <LineaTiempo
          hitos={lista(d.actores)
            .filter((a) => a.propone === true)
            .map((a) => ({
              quien: texto(a.nombre),
              fecha: texto(a.primera) || null,
              que:
                a.primera_origen === "trayectoria"
                  ? "Lo propuso en su registro oficial (trayectoria)"
                  : a.primera
                    ? "Primera propuesta registrada"
                    : "Propone",
              referencia: texto(a.primera_clave) || undefined,
            }))}
          base="Primera vez que cada uno propuso algo del tema, sobre los datos disponibles: solo hay trayectoria legislativa de algunos actores."
        />
        {lista(d.lado_a_lado).length > 0 ? <LadoALado lados={lista(d.lado_a_lado)} /> : temas(d, {} as HallazgoResumen)}
        {lista(d.disputas).map((x) => (
          <Disputa key={texto(x.rival_id)} x={x} />
        ))}
      </>
    ),
  },
  // 9 dic 2026: R-03 y R-13
  le_disputan_su_tema: {
    subgrupo: "temas",
    cuerpo: (d) => (
      <>
        <Disputa x={(d.disputa ?? {}) as Datos} />
        {temas(d, {} as HallazgoResumen)}
      </>
    ),
  },
  vacio_del_actor: {
    subgrupo: "temas",
    cuerpo: (d) => (
      <>
        <Barras
          filas={lista(d.temas).map((t) => ({
            rotulo: texto(t.tema),
            valor: numero(t.n),
            clase: "hb-f-serie",
            texto: `${cifra(numero(t.n))} de los demás`,
          }))}
        />
        <p className="hb-base">
          Afirmaciones de los demás contendientes en cada tema; {texto(d.actor)} no tiene ninguna. Base: {cifra(numero(d.documentos))} documentos suyos en la ventana.
        </p>
      </>
    ),
  },
  contraste_concrecion: {
    subgrupo: "propuestas",
    cuerpo: (d) => {
      const c = (d.concreto ?? {}) as Datos
      const g = (d.general ?? {}) as Datos
      return <Comparativa a={{ rotulo: texto(c.nombre), valor: texto(c.nivel) }} b={{ rotulo: texto(g.nombre), valor: texto(g.nivel) }} />
    },
  },
  candidato_contra_partido: {
    subgrupo: "candidato_partido",
    cuerpo: (d) => (
      <div className="hb-casas">
        {lista(d.comparaciones).map((c, i) => (
          <div key={`${texto(c.encuesta)}-${i}`} className="hb-casa">
            <p className="hb-cn">
              <b>{texto(c.casa)}</b>
              <span>
                {fecha(c.fecha)} · «{texto(c.escenario)}»
              </span>
            </p>
            <Barras
              filas={[
                { rotulo: texto(d.candidato), valor: numero(c.candidato), clase: "hb-f-cand", texto: `${cifra(numero(c.candidato))} %` },
                { rotulo: texto(c.partido), valor: numero(c.valor_partido), clase: "hb-f-part", texto: `${cifra(numero(c.valor_partido))} %` },
              ]}
            />
          </div>
        ))}
      </div>
    ),
  },
  // 9 dic 2026: R-14 y R-15
  casas_no_coinciden: {
    subgrupo: "casas",
    cuerpo: (d) => (
      <>
        <div className="hb-casas">
          {lista(d.lideres).flatMap((l) =>
            lista(l.lecturas).map((c, i) => (
              <div key={`${texto(c.encuesta)}-${texto(c.escenario)}-${i}`} className="hb-casa">
                <p className="hb-cn">
                  <b>{texto(c.casa)}</b>
                  <span>
                    {fecha(c.fecha)} · «{texto(c.escenario)}» · margen ±{cifra(numero(c.margen))}
                  </span>
                </p>
                <Barras
                  filas={[
                    { rotulo: texto(l.actor), valor: numero(c.valor), clase: "hb-f-cand", texto: `${cifra(numero(c.valor))} %` },
                    { rotulo: texto(c.segundo), valor: numero(c.valor_segundo), clase: "hb-f-part", texto: `${cifra(numero(c.valor_segundo))} %` },
                  ]}
                />
              </div>
            )),
          )}
        </div>
        {lista(d.fuera).length > 0 && (
          <p className="hb-base">
            No cuentan: {lista(d.fuera).map((f) => `${texto(f.casa)} «${texto(f.escenario)}» (${texto(f.motivo)})`).join("; ")}.
          </p>
        )}
      </>
    ),
  },
  tendencia_misma_casa: {
    subgrupo: "tendencia_casa",
    cuerpo: (d) => {
      const fechas = Array.isArray(d.fechas) ? d.fechas.map(texto) : []
      return (
        <div className="hb-casas">
          {lista(d.series).map((s) => (
            <div key={texto(s.actor)} className="hb-casa">
              <p className="hb-cn">
                <b>{texto(s.actor)}</b>
                <span>
                  {(numero(s.cambio) ?? 0) > 0 ? "sube" : "baja"} {cifra(Math.abs(numero(s.cambio) ?? 0))} puntos · margen ±{cifra(numero(d.margen))}
                </span>
              </p>
              <Barras
                filas={(Array.isArray(s.valores) ? s.valores : []).map((v, i) => ({
                  rotulo: fecha(fechas[i]),
                  valor: numero(v),
                  clase: "hb-f-serie",
                  texto: `${cifra(numero(v))} %`,
                }))}
              />
            </div>
          ))}
        </div>
      )
    },
  },
  extremo_estatal: { subgrupo: "extremos", cuerpo: (d) => <Extremos d={d} /> },
  cambio_fuerte: {
    subgrupo: "cambios",
    cuerpo: (d) => (
      <Barras
        filas={lista(d.municipios).map((m) => ({
          rotulo: texto(m.municipio),
          valor: (numero(m.valor) ?? 0) - (numero(m.antes) ?? 0),
          clase: "hb-f-serie",
          texto: `${cifra(numero(m.antes))} → ${cifra(numero(m.valor))} ${texto(d.unidad)}`.trim(),
        }))}
      />
    ),
  },
  cifra_titular: { subgrupo: "titulares", cuerpo: () => null },
  // 9 dic 2026: escucha social (R-01, R-02, R-04, R-05 y R-07)
  dolor_sin_voz: {
    subgrupo: "dolor",
    cuerpo: (d) => (
      <>
        <Barras
          filas={[...lista(d.municipios)]
            .sort((x, y) => (numero(y.senales) ?? 0) - (numero(x.senales) ?? 0))
            .slice(0, 8)
            .map((m) => ({ rotulo: texto(m.nombre), valor: numero(m.senales), clase: "hb-f-serie", texto: `${cifra(numero(m.senales))} señales` }))}
        />
        {lista(d.del_tema).length > 0 && (
          <p className="hb-lectura">
            Del tema general sí hablan: {lista(d.del_tema).map((x) => `${texto(x.actor)} (${cifra(numero(x.n))})`).join(", ")}
          </p>
        )}
      </>
    ),
  },
  dolor_persistente: {
    subgrupo: "dolor",
    cuerpo: (d) => (
      <Barras
        filas={lista(d.meses).map((m) => ({
          rotulo: mesCorto(m.mes),
          valor: numero(m.senales),
          clase: "hb-f-serie",
          texto: `${cifra(numero(m.senales))} de ${cifra(numero(m.total))}`,
        }))}
      />
    ),
  },
  dolor_que_crece: {
    subgrupo: "dolor",
    cuerpo: (d) => (
      <Comparativa
        a={{ rotulo: mesCorto(d.mes), valor: cifra(numero(d.p1)), unidad: "% de las señales", nota: `${cifra(numero(d.en_mes))} de ${cifra(numero(d.total_mes))}` }}
        b={{ rotulo: "Meses anteriores", valor: cifra(numero(d.p0)), unidad: "% de las señales", nota: `${cifra(numero(d.antes))} de ${cifra(numero(d.total_antes))}` }}
      />
    ),
  },
  discurso_contra_demanda: {
    subgrupo: "discurso_demanda",
    cuerpo: (d) => (
      <DosListas
        a={{ titulo: `De qué habla ${texto(d.actor)}`, filas: lista(d.temas_actor) }}
        b={{ titulo: "Qué pide la gente", filas: lista(d.temas_demanda) }}
      />
    ),
  },
  percepcion_por_emisor: {
    subgrupo: "percepcion",
    cuerpo: (d) => (
      <Barras
        filas={lista(d.quien).map((q) => {
          const t = (q.tonos ?? {}) as Datos
          return {
            rotulo: texto(q.quien),
            valor: numero(q.n),
            clase: "hb-f-serie",
            texto: `${cifra(numero(q.n))}: ${cifra(numero(t.favorable))} a favor, ${cifra(numero(t.desfavorable))} en contra`,
          }
        })}
      />
    ),
  },
  coincidencia_demanda: {
    subgrupo: "demanda",
    cuerpo: (d) => (
      <Comparativa
        a={{ rotulo: `Demanda sobre «${texto(d.tema)}»`, valor: cifra(numero(d.independientes)), unidad: "documentos", nota: "sin contar medio propio" }}
        b={{ rotulo: texto(d.indicador), valor: cifra(numero(d.valor)), unidad: texto(d.unidad), nota: `${texto(d.periodo)} · quintil más desfavorable` }}
        signo="y"
      />
    ),
  },
  prioritario_sin_atencion: {
    subgrupo: "prioritarios",
    cuerpo: (d) => (
      <Comparativa
        a={{ rotulo: "Lugar en la prioridad", valor: `n.º ${texto(d.lugar)}`, nota: `de ${texto(d.con_indice)} municipios con índice` }}
        b={{
          rotulo: `Visitas publicadas en ${texto(d.dias)} días`,
          valor: "0",
          nota: numero(d.documentos) ? `lo mencionó en ${texto(d.documentos)} documentos` : "ni menciones",
        }}
      />
    ),
  },
}

/** Subgrupo de un hallazgo: por su regla; sin regla (persona o paquete), Criterio humano. */
export function subgrupoDe(h: Pick<HallazgoResumen, "regla">): string {
  if (!h.regla) return "humano"
  return REGLAS[h.regla]?.subgrupo ?? "humano"
}

/** La pieza de su regla, si la regla la tiene y el hallazgo trae sus datos. */
export function cuerpoDe(h: HallazgoResumen): ReactNode {
  const regla = h.regla ? REGLAS[h.regla] : undefined
  if (!regla || !h.datos || Object.keys(h.datos).length === 0) return null
  return regla.cuerpo(h.datos as Datos, h)
}

/** Título corto de la tarjeta a partir de sus datos (la oración completa va debajo). */
export function tituloDe(h: HallazgoResumen): string {
  const d = (h.datos ?? {}) as Datos
  switch (h.regla) {
    case "alerta":
      return [texto(d.nombre), texto(d.municipio)].filter(Boolean).join(" en ") || "Alerta"
    case "ataque_nuevo":
    case "ataque_intensificado":
      return `${texto(d.actor)} ➜ ${texto(d.blanco_nombre)}`
    case "inconsistencia":
    case "cambio_de_cifra":
      return `${texto(d.actor)}: ${texto(d.indicador)}`
    case "tema_vacio":
    case "tema_exclusivo":
    case "tema_disputado":
    case "contraste_concrecion":
      return texto(d.tema)
    case "le_disputan_su_tema":
      return `${texto(d.tema)} · ${texto(((d.disputa ?? {}) as Datos).rival)}`
    case "vacio_del_actor":
      return `Lo que no toca ${texto(d.actor)}`
    case "candidato_contra_partido":
      return d.general === true ? `${texto(d.candidato)} en varias casas` : `${texto(d.candidato)} · ${texto(lista(d.comparaciones)[0]?.casa)}`
    case "casas_no_coinciden":
      return "Quién va primero según cada casa"
    case "tendencia_misma_casa":
      return `${texto(d.casa)} · «${texto(d.escenario)}»`
    case "extremo_estatal":
    case "cambio_fuerte":
      return texto(d.indicador)
    case "prioritario_sin_atencion":
      return `${texto(d.municipio)} · n.º ${texto(d.lugar)}`
    case "coincidencia_demanda":
      return `${texto(d.municipio)} · ${texto(d.tema)}`
    case "dolor_sin_voz":
    case "dolor_persistente":
    case "dolor_que_crece":
      return texto(d.asunto)
    case "discurso_contra_demanda":
      return `${texto(d.actor)} · ${texto(d.municipio)}`
    case "percepcion_por_emisor":
      return `Lo que se dice de ${texto(d.actor)}`
    default:
      return ""
  }
}

// -------------------------------------------------------------------------------------- antigüedad

export const BANDAS: { clave: string; nombre: string; ayuda: string; icono: string }[] = [
  { clave: "nuevo", nombre: "Nuevo", ayuda: "De los últimos 7 días", icono: "●" },
  { clave: "vigente", nombre: "Vigente", ayuda: "De 8 a 30 días", icono: "■" },
  { clave: "antiguo", nombre: "Con más tiempo", ayuda: "Más de 30 días", icono: "○" },
]

export function diasDesde(f: string, hoy: Date = new Date()): number {
  const [a, m, d] = f.slice(0, 10).split("-").map(Number)
  const inicio = Date.UTC(a ?? 1970, (m ?? 1) - 1, d ?? 1)
  const hoyUtc = Date.UTC(hoy.getFullYear(), hoy.getMonth(), hoy.getDate())
  return Math.max(0, Math.round((hoyUtc - inicio) / 86_400_000))
}

export function bandaDe(f: string, hoy?: Date): string {
  const n = diasDesde(f, hoy)
  return n <= 7 ? "nuevo" : n <= 30 ? "vigente" : "antiguo"
}

// ------------------------------------------------------------------------------- alertas agrupadas

/** Una tarjeta por sujeto: las alertas del mismo actor o tema en el mismo lugar se juntan (la más reciente
 * primero) y las demás quedan como su historial. Los demás hallazgos van uno por tarjeta. */
export function agruparTarjetas(hs: HallazgoResumen[]): HallazgoResumen[][] {
  const grupos = new Map<string, HallazgoResumen[]>()
  for (const h of hs) {
    const d = (h.datos ?? {}) as Datos
    const clave =
      h.regla === "alerta" && d.nombre
        ? `alerta|${texto(d.alcance)}|${texto(d.dimension)}|${texto(d.nombre)}|${texto(d.cvegeo ?? d.municipio)}|${texto(d.semanas)}`
        : h.hallazgo_id
    grupos.set(clave, [...(grupos.get(clave) ?? []), h])
  }
  return [...grupos.values()].map((g) => [...g].sort((x, y) => y.fecha.localeCompare(x.fecha) || y.hallazgo_id.localeCompare(x.hallazgo_id)))
}

const ORDEN_CONFIANZA: Record<string, number> = { alta: 0, media: 1, baja: 2 }

/** El más fuerte de un grupo: mayor confianza y, a igual confianza, el más reciente. */
export function masFuerte(hs: HallazgoResumen[]): HallazgoResumen | undefined {
  return [...hs].sort(
    (a, b) => (ORDEN_CONFIANZA[a.confianza] ?? 3) - (ORDEN_CONFIANZA[b.confianza] ?? 3) || b.fecha.localeCompare(a.fecha),
  )[0]
}

/** «Lo más relevante hoy»: lo marcado primero; después, de lo nuevo, el más fuerte de cada tipo distinto,
 * con los de criterio humano y las cifras que no cuadran por delante. Tres como máximo. */
export function masRelevantes(hs: HallazgoResumen[]): HallazgoResumen[] {
  const peso = ["humano", "cifras", "dolor", "prioritarios", "ataques", "candidato_partido", "temas", "alertas"]
  const lugar = (h: HallazgoResumen) => {
    const i = peso.indexOf(subgrupoDe(h))
    return i < 0 ? peso.length : i
  }
  const marcados = hs.filter((h) => h.atencion)
  const nuevos = hs.filter((h) => !h.atencion && bandaDe(h.fecha) === "nuevo")
  const porTipo = new Map<string, HallazgoResumen[]>()
  for (const h of nuevos) porTipo.set(subgrupoDe(h), [...(porTipo.get(subgrupoDe(h)) ?? []), h])
  const fuertes = [...porTipo.values()].map((g) => masFuerte(g)).filter((h): h is HallazgoResumen => h !== undefined)
  fuertes.sort((a, b) => lugar(a) - lugar(b) || (ORDEN_CONFIANZA[a.confianza] ?? 3) - (ORDEN_CONFIANZA[b.confianza] ?? 3))
  return [...marcados, ...fuertes].slice(0, 3)
}
