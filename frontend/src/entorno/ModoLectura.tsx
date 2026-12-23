/**
 * Modo lectura de «Entorno político» (9 dic 2026; maqueta `Diseño/Maquetas/maqueta-entorno/modo-lectura-v1.html`).
 * Para el candidato y su equipo, pensado para el teléfono: se lee de arriba abajo, sin pestañas ni filtros. Cuatro
 * bloques que abren con una frase en palabras (las cifras van como contexto): esta semana, lo que dicen de ti, tus
 * flancos y tus rivales. Esconde los controles del operador (marcar, filtros, tablas, etiquetas internas) y conserva
 * lo que exigen las reglas en forma compacta: R10 y R7 en el pie, «medio propio» en cada frase (R8), «resumido por
 * la prensa» cuando no es cita textual y la fuente de cada frase. Todo sale de `GET /api/entorno/lectura`.
 */
import { MedioPropio } from "../discurso/Piezas"
import { formatearFecha } from "../territorial/formato"
import type { Catalogo, Cita, CitaPercepcion, ResumenLectura } from "./conversacion"
import { nombreEn } from "./conversacion"
import { iniciales } from "./Portada"
import { CONCRECION, QUIEN } from "./rotulos"

const entero = (n: number) => new Intl.NumberFormat("es-MX").format(n)
const numero = (v: string, unidad = "") =>
  Number(v).toLocaleString("es-MX", { maximumFractionDigits: 1, useGrouping: !/^años?$/i.test(unidad.trim()) })
const directa = (c: { forma: string }) => c.forma === "cita_directa"
const texto = (c: Cita) => (directa(c) ? `«${c.texto}»` : c.texto)
const tituloDato = (clave: string) => {
  const t = clave.replaceAll("_", " ").trim()
  return t.charAt(0).toUpperCase() + t.slice(1)
}

function Frase({ c, quien }: { c: Cita; quien: string }) {
  const liga = c.enlace || c.url
  return (
    <figure className="lec-frase">
      <blockquote className={directa(c) ? "" : "lec-parafrasis"}>{texto(c)}</blockquote>
      <figcaption>
        <b>{quien}</b>
        <span>
          {c.medio} {c.medio_propio && <MedioPropio />}
        </span>
        <span>{formatearFecha(c.fecha)}</span>
        {!directa(c) && <span className="lec-resumido">resumido por la prensa</span>}
        {liga && (
          <a href={liga} target="_blank" rel="noreferrer">
            Ver nota<span className="sr-only">: {c.titulo}</span>
          </a>
        )}
      </figcaption>
    </figure>
  )
}

function Juicio({ p }: { p: CitaPercepcion }) {
  const tono = p.tono === "favorable" ? "a favor" : p.tono === "mixto" ? "mixto" : "en contra"
  return (
    <figure className="lec-frase" data-tono={p.tono}>
      <blockquote>«{p.cita}»</blockquote>
      <figcaption>
        <span className="lec-tono" data-tono={p.tono}>
          {tono}
        </span>
        <b>{QUIEN[p.quien] ?? p.quien}</b>
        <span>
          {p.medio} {p.medio_propio && <MedioPropio />}
        </span>
        <span>{formatearFecha(p.fecha)}</span>
      </figcaption>
    </figure>
  )
}

export function ModoLectura({ l, nombre, catalogo }: { l: ResumenLectura; nombre: (clave: string) => string; catalogo: Catalogo | null }) {
  const tema = (k: string) => nombreEn(catalogo?.temas, k)
  const municipio = (cv: string | null) => (cv ? (catalogo?.municipios.find((m) => m.cvegeo === cv)?.nombre ?? cv) : "")
  const d = l.de_candidato
  const t = d?.por_tono ?? { favorable: 0, desfavorable: 0, mixto: 0 }
  const total = Math.max(1, d?.total ?? 0)
  const propio = d?.favorables_de_su_partido ?? 0
  return (
    <article className="lec" aria-label="Entorno político en modo lectura">
      <header className="lec-cab">
        <h1>Entorno político</h1>
        <p>
          Semana del {formatearFecha(l.semana)} al {formatearFecha(l.fin)} · periodo del {formatearFecha(l.periodo.desde)} al{" "}
          {formatearFecha(l.periodo.hasta)}
        </p>
        <nav className="lec-indice" aria-label="Contenido">
          <a href="#lec-semana">Esta semana</a>
          <a href="#lec-de-ti">De ti</a>
          <a href="#lec-flancos">Flancos</a>
          <a href="#lec-rivales">Rivales</a>
        </nav>
      </header>

      <section className="lec-sec" id="lec-semana" data-color="dorado" aria-labelledby="lec-semana-t">
        <p className="lec-ceja">Esta semana</p>
        <h2 id="lec-semana-t">Lo que se movió, en sus palabras</h2>
        <p className="lec-entrada">Lo que más creció frente a las semanas anteriores, contado con lo que se dijo.</p>
        {l.movidas.length === 0 && <p className="lec-vacio">Nada de los contendientes se disparó en la última semana cerrada.</p>}
        {l.movidas.map((m) => (
          <div key={`${m.dimension}-${m.sujeto}-${m.cvegeo ?? ""}`}>
            {m.frase && <Frase c={m.frase} quien={nombre(m.frase.actor)} />}
            <p className="lec-contexto">
              {m.dimension === "tema" ? `Se habló más de lo usual de ${tema(m.sujeto).toLowerCase()}` : `${nombre(m.sujeto)} habló más de lo usual`}
              {m.alcance === "municipal" && m.cvegeo ? ` en ${municipio(m.cvegeo)}` : ""}: {entero(m.conteo)} afirmaciones
              {m.previos.length ? ` contra ${m.previos.join(" y ")} antes` : ""}.
            </p>
          </div>
        ))}
      </section>

      {d && (
        <section className="lec-sec" id="lec-de-ti" data-color="rojo" aria-labelledby="lec-de-ti-t">
          <p className="lec-ceja">Lo que dicen de ti</p>
          <h2 id="lec-de-ti-t">{d.total === 0 ? "Sin juicios en prensa en el periodo" : `${t.favorable ?? 0} de ${d.total} juicios en prensa te favorecen`}</h2>
          {d.total > 0 && (
            <>
              <p className="lec-entrada">
                En el periodo: <b>{t.favorable ?? 0} a favor</b>, <b>{t.desfavorable ?? 0} en contra</b>
                {t.mixto ? ` y ${t.mixto} mixtos` : ""}. {propio > 0 && <b>{propio} de los favorables vienen de tu propio partido. </b>}
                {d.lo_nombran_rivales === 0 ? "Ningún rival te nombró." : `${entero(d.lo_nombran_rivales)} afirmaciones de rivales te nombran.`}
              </p>
              <span
                className="lec-barra"
                role="img"
                aria-label={`${(t.favorable ?? 0) - propio} a favor de otras voces, ${propio} de tu partido, ${t.mixto ?? 0} mixtos y ${t.desfavorable ?? 0} en contra`}
              >
                <span data-tono="favorable" style={{ width: `${(((t.favorable ?? 0) - propio) / total) * 100}%` }} />
                <span data-tono="propio" style={{ width: `${(propio / total) * 100}%` }} />
                <span data-tono="mixto" style={{ width: `${((t.mixto ?? 0) / total) * 100}%` }} />
                <span data-tono="desfavorable" style={{ width: `${((t.desfavorable ?? 0) / total) * 100}%` }} />
              </span>
              <p className="lec-ley" aria-hidden="true">
                <span data-tono="favorable">a favor, otras voces</span>
                <span data-tono="propio">a favor, tu partido</span>
                <span data-tono="desfavorable">en contra</span>
              </p>
              {d.en_contra.length > 0 && (
                <>
                  <h3 className="lec-sub" data-tono="desfavorable">
                    Lo que dicen en contra
                  </h3>
                  {d.en_contra.map((p) => (
                    <Juicio key={p.id} p={p} />
                  ))}
                </>
              )}
              {d.a_favor_fuera_de_su_partido.length > 0 && (
                <>
                  <h3 className="lec-sub" data-tono="favorable">
                    Lo más reciente a favor, de voces fuera de tu partido
                  </h3>
                  {d.a_favor_fuera_de_su_partido.map((p) => (
                    <Juicio key={p.id} p={p} />
                  ))}
                </>
              )}
            </>
          )}
        </section>
      )}

      <section className="lec-sec" id="lec-flancos" data-color="rojo-oscuro" aria-labelledby="lec-flancos-t">
        <p className="lec-ceja">Tus flancos</p>
        <h2 id="lec-flancos-t">Lo que te pueden reclamar</h2>
        <p className="lec-entrada">
          Cifras tuyas que no coinciden con el dato oficial o que has dicho de varias formas, y temas donde un rival ya propone y tú no. Solo
          informa: cada punto con su fuente.
        </p>
        {l.difieren.map((c) => (
          <div key={c.cifra_id} className="lec-flanco">
            <h3>{c.indicador}</h3>
            <div className="lec-vs">
              <div>
                <span>Dijiste ({formatearFecha(c.fecha)})</span>
                <b>
                  {numero(c.valor, c.unidad)}
                  {c.valor_maximo ? `–${numero(c.valor_maximo, c.unidad)}` : ""} {c.unidad}
                </b>
              </div>
              <div>
                <span>Dato oficial comparable</span>
                <b>
                  {numero(c.valor_oficial, c.unidad)} {c.unidad}
                </b>
              </div>
            </div>
            <p className="lec-contexto">
              {c.fuente}
              {c.diferencia_relativa && ` · diferencia de ${Math.round(Number(c.diferencia_relativa) * 100)} %`}
            </p>
            {c.cita && (
              <p className="lec-cita">
                {texto(c.cita)} — {c.cita.medio} {c.cita.medio_propio && <MedioPropio />}
              </p>
            )}
          </div>
        ))}
        {l.versiones.map((v) => (
          <div key={v.clave} className="lec-flanco" data-tipo="versiones">
            <h3>
              {tituloDato(v.clave)}: lo has dicho de {v.valores_distintos} formas
            </h3>
            <ul className="lec-versiones">
              {v.versiones.map((x, i) => (
                <li key={`${x.fecha}-${i}`}>
                  <b>
                    {numero(x.valor, x.unidad)}
                    {x.valor_maximo ? `–${numero(x.valor_maximo, x.unidad)}` : ""}
                  </b>
                  <span>
                    {x.unidad} · {formatearFecha(x.fecha)}
                    {x.cita && ` · ${x.cita.medio}`} {x.cita?.medio_propio && <MedioPropio />}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        ))}
        {l.difieren.length === 0 && l.versiones.length === 0 && <p className="lec-vacio">Ninguna cifra tuya difiere del dato oficial ni la has dicho de varias formas.</p>}
        <h3 className="lec-h3">Dónde te ganan la propuesta</h3>
        {l.te_ganan.length === 0 ? (
          <p className="lec-vacio">En ningún tema un rival propone y tú no.</p>
        ) : (
          <ul className="lec-temas">
            {l.te_ganan.map((x) => (
              <li key={x.tema}>
                <b>{x.descripcion}</b>
                <span>{x.quienes.map(([c, n]) => `${nombre(c)}: ${(CONCRECION[n ?? ""] ?? "propuesta").toLowerCase()}`).join(" · ")}</span>
              </li>
            ))}
          </ul>
        )}
        {l.solo_suyos.length > 0 && (
          <>
            <h3 className="lec-h3">Temas que solo tú propones</h3>
            <p className="lec-chips">
              {l.solo_suyos.map((x) => (
                <span key={x.tema}>{x.descripcion}</span>
              ))}
            </p>
          </>
        )}
      </section>

      <section className="lec-sec" id="lec-rivales" data-color="marino" aria-labelledby="lec-rivales-t">
        <p className="lec-ceja">Tus rivales</p>
        <h2 id="lec-rivales-t">Qué dicen y qué se dice de ellos</h2>
        <p className="lec-entrada">Lo último que dijo cada uno (primero sus citas textuales), cómo lo tratan y cuánto propone.</p>
        <div className="lec-rivales" role="list">
          {l.rivales.map((r) => (
            <div key={r.actor} className="lec-rival" role="listitem" data-inactivo={r.afirmaciones === 0 || undefined}>
              <p className="lec-rival-nom">
                <span className="lec-av" aria-hidden="true">
                  {iniciales(nombre(r.actor))}
                </span>
                <span>
                  <b>{nombre(r.actor)}</b>
                  <span>{r.afirmaciones ? `${entero(r.afirmaciones)} afirmaciones; la última el ${r.ultima ? formatearFecha(r.ultima) : "—"}` : "Sin actividad en el periodo"}</span>
                </span>
              </p>
              {r.frase && (
                <>
                  <p className={directa(r.frase) ? "lec-rival-q" : "lec-rival-q lec-parafrasis"}>{texto(r.frase)}</p>
                  <p className="lec-contexto">
                    {r.frase.medio} {r.frase.medio_propio && <MedioPropio />} · {formatearFecha(r.frase.fecha)}
                    {!directa(r.frase) && " · resumido por la prensa"}{" "}
                    {(r.frase.enlace || r.frase.url) && (
                      <a href={r.frase.enlace || r.frase.url} target="_blank" rel="noreferrer">
                        Ver nota
                      </a>
                    )}
                  </p>
                </>
              )}
              {r.afirmaciones > 0 && (
                <>
                  <p className="lec-rival-fila">
                    Lo que se dice: <b>{r.por_tono.favorable ?? 0} a favor, {r.por_tono.desfavorable ?? 0} en contra</b>
                    {r.por_tono.mixto ? `, ${r.por_tono.mixto} mixtos` : ""}
                  </p>
                  {r.en_contra && (
                    <p className="lec-rival-fila">
                      <span className="lec-tono" data-tono={r.en_contra.tono}>
                        en contra
                      </span>{" "}
                      «{r.en_contra.cita}» <span className="lec-contexto">— {QUIEN[r.en_contra.quien] ?? r.en_contra.quien}, {r.en_contra.medio}</span>
                    </p>
                  )}
                  <p className="lec-rival-fila">
                    Propuestas con respaldo en el periodo: <b>{r.propuestas}</b>
                  </p>
                </>
              )}
            </div>
          ))}
        </div>
      </section>

      <footer className="lec-pie">
        <p>
          <b>Señales de lo que se publica, no una encuesta</b> (R10). Lo preparó el equipo de análisis; nada aquí es una recomendación (R7).
        </p>
        <p>Cada frase lleva su medio y su fecha. «Resumido por la prensa» indica que no es una cita textual. «Medio propio» marca lo publicado por medios del candidato (R8).</p>
      </footer>
    </article>
  )
}
