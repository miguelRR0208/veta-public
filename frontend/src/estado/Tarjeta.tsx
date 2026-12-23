import { type CSSProperties, lazy, type ReactNode, Suspense, useContext, useState } from "react"

import type { Lectura } from "../territorial/datos"
import { OrigenDato } from "../territorial/ficha/OrigenDato"
import { formatearFecha } from "../territorial/formato"
import type { Api, Seccion, TarjetaDatos, TarjetaIndice, Variante } from "./datos"
import { cifra, nombreMarca } from "./formato"
import { Cuadricula, Medidor, Segmentos } from "./graficas/GraficasHtml"
import { aDatos, esGraficaHtml, notaNacional, sinValores } from "./graficas/opciones"
import { ContextoTema } from "./tema"

// ECharts baja la primera vez que una tarjeta con gráfica tiene datos (carga diferida).
const GraficaEstado = lazy(() => import("./graficas/GraficaEstado").then((m) => ({ default: m.GraficaEstado })))

interface Props {
  tema: string
  indice: TarjetaIndice
  /** La sección del tema; `null` si no se pidió (un tema sin datos no la necesita). */
  seccion: Lectura<Seccion> | null
  reintentar: () => void
  api: Api
  /** Para «Ver en el mapa»; sin él el enlace abre la página completa. */
  navegar?: (ruta: string) => void
}

/** La dirección del mapa territorial con el indicador elegido (`/territorial?indicador=…`). */
export const rutaMapaIndicador = (indicador: string) => `/territorial?${new URLSearchParams({ indicador }).toString()}`

const ANCHOS_BARRA = [92, 70, 84, 48, 63]

function Esqueleto({ texto }: { texto: string }) {
  return (
    <div className="est-esq" aria-hidden="true">
      <span>{texto}</span>
      {ANCHOS_BARRA.map((w) => (
        <i key={w} style={{ width: `${w}%` }} />
      ))}
    </div>
  )
}

/** Cifra clave y lectura revisadas de la tarjeta (a la izquierda de la gráfica; arriba en el teléfono). */
function Lado({ lectura }: { lectura: NonNullable<TarjetaDatos["lectura"]> }) {
  return (
    <aside className="est-lectura" aria-label="Lectura de la gráfica">
      {lectura.cifra_texto && <div className="est-lectura-v">{lectura.cifra_texto}</div>}
      <div className="est-lectura-t">{lectura.etiqueta ? `${lectura.etiqueta}, ${lectura.periodo}` : lectura.periodo}</div>
      <p className="est-lectura-n">{lectura.texto}</p>
    </aside>
  )
}

/** El lugar de la lectura mientras llega la sección: la tarjeta del índice ya sabe que la traerá. */
function LadoEsqueleto() {
  return <aside className="est-lectura est-lectura-esq" aria-hidden="true" />
}

/** Con lectura, la columna va a un lado de la gráfica; sin ella, la gráfica queda como siempre. */
function Cuerpo({ lado, children }: { lado: ReactNode; children: ReactNode }) {
  if (!lado) return <>{children}</>
  return (
    <div className="est-cuerpo-t lado">
      {lado}
      <div className="est-cuerpo-graf">{children}</div>
    </div>
  )
}

/**
 * Una tarjeta de «Mi estado». Tres estados: en espera de su fuente (no hay dato; se pinta desde el índice,
 * sin pedir nada), cargando (esqueleto con el alto definitivo, para que la página no brinque) y con datos.
 * Con datos muestra su gráfica; «Ver tabla» la cambia por sus valores (la alternativa accesible de toda
 * gráfica) y «Mostrar valores» escribe la cifra en cada marca. Cambiar de periodo no pide nada.
 */
export function Tarjeta({ tema, indice, seccion, reintentar, api, navegar }: Props) {
  const datos = seccion?.estado === "listo" ? (seccion.datos.tarjetas.find((t) => t.clave === indice.clave) ?? null) : null
  const [periodo, setPeriodo] = useState<string | null>(null)
  const [valores, setValores] = useState(false)
  const [enTabla, setEnTabla] = useState(false)
  const modo = useContext(ContextoTema)
  const variantes = datos?.variantes ?? []
  const variante = variantes.find((v) => v.periodo === periodo) ?? variantes[0] ?? null
  const grafica = datos && variante ? aDatos(datos, variante) : null
  const alto: CSSProperties = indice.alto_px === null || indice.alto_px === undefined ? { minHeight: 240 } : { height: indice.alto_px }
  const lectura = datos?.lectura ?? null
  const lado = lectura ? <Lado lectura={lectura} /> : null
  const idTitulo = `est-t-${indice.clave}`
  const enHtml = esGraficaHtml(indice.tipo)
  const vacia = grafica !== null && sinValores(grafica)
  // Con eje por categoría la barra lleva el periodo además de los botones: en el teléfono son dos renglones,
  // y se reservan desde el esqueleto para que la página no brinque al llegar los datos.
  const claseBarra = `est-barra${indice.eje === "categoria" ? " con-periodo" : ""}`

  return (
    <article className={`est-tarjeta w${indice.ancho}`} id={`${tema}-${indice.clave}`} aria-labelledby={idTitulo}>
      <h4 id={idTitulo}>{indice.titulo}</h4>
      <p className="est-sub">{indice.subtitulo}</p>

      {!indice.con_datos ? (
        <div className="est-espera" role="note">
          <b>En espera de su fuente</b>
          <span>{indice.motivo_sin_dato ?? "Todavía no hay datos cargados para esta gráfica."}</span>
        </div>
      ) : seccion?.estado === "error" ? (
        <div className="est-lienzo est-falla" style={alto} role="alert">
          <span>No se pudo cargar.</span>
          <button type="button" className="est-btn" onClick={reintentar}>
            Reintentar
          </button>
        </div>
      ) : datos && variante && grafica ? (
        <>
          <div className={claseBarra}>
            {variantes.length > 1 ? (
              <div className="est-seg" role="group" aria-label="Periodo">
                {variantes.map((v) => (
                  <button key={v.periodo} type="button" aria-pressed={v === variante} onClick={() => setPeriodo(v.periodo ?? null)}>
                    {v.periodo}
                  </button>
                ))}
              </div>
            ) : (
              variante.periodo && <span className="est-periodo">{variante.periodo}</span>
            )}
            <span className="est-barra-der">
              {!enHtml && !enTabla && !vacia && (
                <button type="button" className="est-btn" aria-pressed={valores} onClick={() => setValores((v) => !v)}>
                  {valores ? "Ocultar valores" : "Mostrar valores"}
                </button>
              )}
              <button type="button" className="est-btn" aria-pressed={enTabla} onClick={() => setEnTabla((v) => !v)}>
                {enTabla ? "Ver gráfica" : "Ver tabla"}
              </button>
            </span>
          </div>
          <Cuerpo lado={lado}>
            {enTabla ? (
              <div className="est-lienzo est-tabla" style={alto}>
                <TablaDatos tarjeta={datos} variante={variante} />
              </div>
            ) : vacia ? (
              <div className="est-lienzo est-falla" style={alto}>
                <span>Sin dato en este periodo.</span>
              </div>
            ) : enHtml ? (
              <div className="est-lienzo est-html">
                {indice.tipo === "medidor" && <Medidor datos={grafica} />}
                {indice.tipo === "cuadricula" && <Cuadricula datos={grafica} periodo={variante.periodo ?? null} />}
                {indice.tipo === "segmentos" && <Segmentos datos={grafica} />}
              </div>
            ) : (
              <div
                className={`est-lienzo${indice.tipo === "multiples" ? " est-multiples" : ""}`}
                style={{ ...alto, "--rejillas": grafica.series.length } as CSSProperties}
              >
                <Suspense fallback={<Esqueleto texto="Preparando la gráfica…" />}>
                  <GraficaEstado
                    datos={grafica}
                    valores={valores}
                    tema={modo}
                    descripcion={`Gráfica: ${indice.titulo}${variante.periodo ? `, ${variante.periodo}` : ""}. Use «Ver tabla» para los valores.`}
                  />
                </Suspense>
              </div>
            )}
          </Cuerpo>
        </>
      ) : (
        <>
          {/* La barra se reserva desde antes: al llegar los datos la página no brinca. */}
          <div className={claseBarra} aria-hidden="true" />
          <Cuerpo lado={indice.con_lectura ? <LadoEsqueleto /> : null}>
            <div className="est-lienzo" style={alto} role="status" aria-label={`Cargando ${indice.titulo}`}>
              <Esqueleto texto={datos ? "Sin datos en esta sección" : "Cargando datos de la sección…"} />
            </div>
          </Cuerpo>
        </>
      )}

      <PieTarjeta
        indice={indice}
        datos={datos}
        variante={variante}
        nacional={grafica ? notaNacional(grafica) : null}
        api={api}
        navegar={navegar}
      />
    </article>
  )
}

/** Los valores de la gráfica: una fila por categoría y una columna por serie. `null` se escribe «Sin dato». */
export function TablaDatos({ tarjeta, variante }: { tarjeta: TarjetaDatos; variante: Variante }) {
  const porPeriodo = tarjeta.eje === "periodo"
  const conNacional = variante.series.filter((s) => (s.referencia ?? []).some((v) => v !== null && v !== undefined))
  const nombreNacional = (nombre: string) => (variante.series.length === 1 ? "Nacional" : `${nombre} (nacional)`)
  return (
    <table>
      <caption>
        {tarjeta.titulo}
        {variante.periodo ? `, ${variante.periodo}` : ""} · {tarjeta.unidad}
      </caption>
      <thead>
        <tr>
          <th scope="col">{porPeriodo ? "Periodo" : "Categoría"}</th>
          {variante.series.map((s) => (
            <th key={s.nombre} scope="col">
              {s.nombre}
            </th>
          ))}
          {conNacional.map((s) => (
            <th key={`n-${s.nombre}`} scope="col">
              {nombreNacional(s.nombre)}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {tarjeta.categorias.map((categoria, i) => (
          <tr key={categoria}>
            <th scope="row">{categoria}</th>
            {variante.series.map((s) => (
              <td key={s.nombre}>{cifra(s.datos[i])}</td>
            ))}
            {conNacional.map((s) => (
              <td key={`n-${s.nombre}`}>{cifra(s.referencia?.[i] ?? null)}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

interface PropsPie {
  indice: TarjetaIndice
  datos: TarjetaDatos | null
  /** El periodo que se está viendo: de ahí sale el dato de «De dónde sale este dato». */
  variante: Variante | null
  nacional: string | null
  api: Api
  navegar?: (ruta: string) => void
}

function PieTarjeta({ indice, datos, variante, nacional, api, navegar }: PropsPie) {
  const datoId = variante?.series.flatMap((s) => s.dato_ids).find((id) => id !== null && id !== undefined) ?? null
  const mapa = indice.nivel === "municipio" && indice.mapa_indicador ? rutaMapaIndicador(indice.mapa_indicador) : null
  // «preliminar» no se repite en «Calidad del dato»: la API manda su nota con los periodos (sesión 4).
  const marcasDeCalidad = (datos?.marcas ?? []).filter((m) => m !== "preliminar")
  return (
    <div className="est-pie">
      {indice.con_datos && (
        <div>
          {datos && datos.variantes.length > 0 ? (
            <>
              <b>Fuente</b> {datos.fuentes.join(", ") || "sin siglas"} · <b>Corte</b> {formatearFecha(datos.fecha_corte)} ·{" "}
            </>
          ) : (
            <>
              <b>Fuente y corte</b> … ·{" "}
            </>
          )}
          <b>Unidad</b> {indice.unidad}
          {datoId !== null && <OrigenDato api={api} datoId={datoId} />}
        </div>
      )}
      <div>
        {indice.nivel === "estado" ? (
          <span className="est-nivel" title="La fuente es representativa por estado, no por municipio">
            Solo estatal
          </span>
        ) : (
          <span className="est-nivel mun">
            <span aria-hidden="true">◉ </span>Existe por municipio
          </span>
        )}
        {mapa && (
          <a
            className="est-ver-mapa"
            href={mapa}
            onClick={(e) => {
              if (!navegar || e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return
              e.preventDefault()
              navegar(mapa)
            }}
          >
            Ver en el mapa →
          </a>
        )}
      </div>
      {marcasDeCalidad.length > 0 && (
        <div className="est-nota">Calidad del dato: {marcasDeCalidad.map(nombreMarca).join(", ")}.</div>
      )}
      {datos?.notas_de_serie.map((nota) => (
        <div key={nota} className="est-nota">
          {nota}
        </div>
      ))}
      {nacional && <div className="est-nota">{nacional}</div>}
      {indice.nota && <div className="est-nota">{indice.nota}</div>}
    </div>
  )
}
