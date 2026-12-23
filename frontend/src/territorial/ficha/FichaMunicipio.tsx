/**
 * Ficha del municipio (UI-04; RF-M1-02, 03, 09; decisiones del 3 nov). Arriba, el resumen (población,
 * superficie y localidades); debajo, una pestaña por ámbito con sus cifras. Cada cifra trae su valor, el
 * contexto estatal entre paréntesis, la diferencia, el lugar entre los municipios, sus marcas, la franja
 * de los municipios y «De dónde sale este dato» (RT-02). Las notas de metodología van al pie de cada ámbito.
 * Al final de las pestañas, en los municipios, «Lo que se dice» y «Visitas» (decisión del 4 nov): su evidencia se
 * abre en un panel lateral que llega hasta el documento, el párrafo o el minuto.
 * E10 (sesión 2): «Lo que se pide», junto a «Lo que se dice»: la demanda ciudadana agregada del municipio.
 *
 * E5 (sesión 4, diseño del 6 nov): «Lo que destaca» va bajo el resumen, antes de las pestañas, y el botón
 * «Resumen informativo» abre la exportación (UI-12) con el resumen municipal ya elegido.
 *
 * C-27 (14 nov 2026): «Buscar una cifra» arriba de las pestañas. Con texto, en lugar de las pestañas se ven
 * las cifras de todos los ámbitos cuyo indicador, tema o ámbito trae cada palabra (sin acentos), agrupadas por
 * ámbito y tema. Escape o «Borrar» regresan a las pestañas.
 *
 * RB-01 (dic 2026): la franja es SVG, la búsqueda se filtra con `useDeferredValue` (escribir no espera a que se
 * pinte) y se muestran 30 cifras a la vez, con «Ver más».
 */
import { Tabs } from "radix-ui"
import { useDeferredValue, useMemo, useState } from "react"

import { Gobierna } from "./Gobierna"
import { baseDe, NOTA_APROXIMADO, textoAproximado } from "../aproximado"
import type { crearCliente, Esquemas } from "../../api/cliente"
import type { Referencia } from "../../discurso/datos"
import { LoQueSeDice } from "../../discurso/LoQueSeDice"
import { LoQueSePide } from "../../discurso/LoQueSePide"
import { Visitas } from "../../discurso/Visitas"
import { VisorEvidencia } from "../../discurso/VisorEvidencia"
import { rutaEntregable } from "../../entregables/datos"
import type { Ficha } from "../datos"
import { formatearDiferencia, formatearFecha, formatearSuperficie, formatearValor, textoSentido } from "../formato"
import { Icono } from "../Icono"
import { GraficaFranja } from "./GraficaFranja"
import { LoQueDestaca } from "./LoQueDestaca"
import { OrigenDato } from "./OrigenDato"

type Api = ReturnType<typeof crearCliente>
type Cifra = Esquemas["CifraSalida"]

/** La población que se muestra en el resumen, con el nombre que trae su indicador. */
const POBLACION = "I-001.POBTOT"
const PESTANA_DISCURSO = "lo-que-se-dice"
const PESTANA_VISITAS = "visitas"
const PESTANA_DEMANDA = "lo-que-se-pide"

const sinAcentos = (texto: string) => texto.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase().trim()

type AmbitoFicha = Ficha["ambitos"][number]

/** Cuántas cifras pinta la búsqueda de una vez (RB-01); «Ver más» suma otras tantas. */
export const TOPE_BUSQUEDA = 30

/** Los mismos ámbitos y temas, con solo las primeras `tope` cifras en orden. */
export function recortarCifras(ambitos: AmbitoFicha[], tope: number): AmbitoFicha[] {
  let quedan = tope
  const salida: AmbitoFicha[] = []
  for (const a of ambitos) {
    if (quedan <= 0) break
    const temas: AmbitoFicha["temas"] = []
    for (const t of a.temas) {
      if (quedan <= 0) break
      const cifras = t.cifras.slice(0, quedan)
      quedan -= cifras.length
      temas.push({ ...t, cifras })
    }
    salida.push({ ...a, temas })
  }
  return salida
}

/** C-27: los ámbitos y temas con solo las cifras que traen cada palabra en el indicador, el tema o el ámbito. */
export function buscarCifras(ambitos: AmbitoFicha[], texto: string): AmbitoFicha[] {
  const palabras = sinAcentos(texto).split(/\s+/).filter(Boolean)
  if (palabras.length === 0) return ambitos
  return ambitos
    .map((a) => ({
      ...a,
      temas: a.temas
        .map((t) => ({
          ...t,
          cifras: t.cifras.filter((c) => {
            const donde = sinAcentos(`${c.indicador.nombre} ${t.nombre} ${a.nombre}`)
            return palabras.every((p) => donde.includes(p))
          }),
        }))
        .filter((t) => t.cifras.length > 0),
    }))
    .filter((a) => a.temas.length > 0)
}

function CifraFicha({ api, cifra, nombre, totales }: { api: Api; cifra: Cifra; nombre: string; totales: Map<string, string | null> }) {
  const { indicador } = cifra
  const base = baseDe(indicador)
  const aproximado = base ? textoAproximado(cifra.valor, totales.get(base.clave), base) : null
  const diferencia = formatearDiferencia(cifra.diferencia_estatal, indicador.unidad)
  const sentido = textoSentido(indicador.sentido)
  const distribucion = cifra.distribucion ?? []
  return (
    <article className="terr-cifra" aria-label={indicador.nombre}>
      <header>
        <h4 title={indicador.definicion}>{indicador.nombre}</h4>
        <OrigenDato api={api} datoId={cifra.dato_id} />
      </header>
      <p className="terr-cifra-valor">
        <strong>{formatearValor(cifra.valor, indicador.unidad)}</strong>
        {cifra.valor_estatal !== null && (
          <span>(Zacatecas: {formatearValor(cifra.valor_estatal, indicador.unidad)})</span>
        )}
      </p>
      {aproximado && (
        <p className="terr-cifra-detalle terr-aproximado" title={NOTA_APROXIMADO}>
          {aproximado}
        </p>
      )}
      {diferencia && <p className="terr-cifra-detalle">{diferencia} frente al estado</p>}
      {cifra.lugar_estatal !== null && (
        <p className="terr-cifra-detalle">
          Lugar {cifra.lugar_estatal} de {cifra.total_lugares}
          {sentido && ` · ${sentido}`}
        </p>
      )}
      {cifra.marcas.length > 0 && (
        <ul className="terr-marcas">
          {cifra.marcas.map((m) => (
            <li key={m.clave}>
              <span aria-hidden="true">▲</span> {m.nombre}
            </li>
          ))}
        </ul>
      )}
      {distribucion.length > 1 && (
        <GraficaFranja
          valores={distribucion}
          valor={cifra.valor}
          estatal={cifra.valor_estatal}
          nombre={nombre}
          unidad={indicador.unidad}
        />
      )}
      {distribucion.length > 1 && (
        <p className="terr-franja-clave" aria-hidden="true">
          <span className="terr-clave-punto" /> {nombre}
          {cifra.valor_estatal !== null && (
            <>
              <span className="terr-clave-linea" /> Zacatecas
            </>
          )}
          <span className="terr-clave-gris" /> demás municipios
        </p>
      )}
      {cifra.periodo_anterior !== null && (
        <p className="terr-cifra-detalle">
          {cifra.periodo_anterior}: {formatearValor(cifra.valor_anterior, indicador.unidad)}
          {cifra.cambio !== null && ` (${formatearDiferencia(cifra.cambio, indicador.unidad)})`}
        </p>
      )}
      <p className="terr-fuente">
        {cifra.fuente ?? "sin fuente"} · {cifra.periodo} · corte {formatearFecha(cifra.fecha_corte)}
      </p>
    </article>
  )
}

interface Props {
  api: Api
  ficha: Ficha
  /** Campaña activa: «lo que destaca» sigue su configuración; sin campaña, un aviso. */
  campanaId?: number | null
  /** Si se da, la ficha ofrece «Resumen informativo» (abre UI-12). */
  navegar?: (ruta: string) => void
}

export function FichaMunicipio({ api, ficha, campanaId = null, navegar }: Props) {
  const { territorio, ambitos } = ficha
  const esMunicipio = territorio.nivel === "municipio"
  const [pestana, setPestana] = useState(ambitos[0]?.clave ?? (esMunicipio ? PESTANA_DISCURSO : ""))
  const [evidencia, setEvidencia] = useState<Referencia | null>(null)
  const [busqueda, setBusqueda] = useState("")
  const [tope, setTope] = useState(TOPE_BUSQUEDA)
  // Escribir no espera al filtro ni al pintado: React los hace cuando hay tiempo.
  const consulta = useDeferredValue(busqueda)
  const buscando = busqueda.trim() !== ""
  const encontrados = useMemo(() => (consulta.trim() !== "" ? buscarCifras(ambitos, consulta) : []), [ambitos, consulta])
  const cuantas = encontrados.reduce((n, a) => n + a.temas.reduce((m, t) => m + t.cifras.length, 0), 0)
  const visibles = useMemo(() => recortarCifras(encontrados, tope), [encontrados, tope])
  const buscar = (texto: string) => {
    setBusqueda(texto)
    setTope(TOPE_BUSQUEDA)
  }
  const todas = ambitos.flatMap((a) => a.temas.flatMap((t) => t.cifras))
  const poblacion = todas.find((c) => c.indicador.clave === POBLACION)
  // Totales de la misma ficha para «≈ N viviendas / hogares / personas» (C-07).
  const totales = new Map(todas.map((c) => [c.indicador.clave, c.valor]))
  const ambitoDe = (indicador: string) =>
    ambitos.find((a) => a.temas.some((t) => t.cifras.some((c) => c.indicador.clave === indicador)))?.clave ?? null

  return (
    <section className="terr-ficha" aria-label={`Ficha de ${territorio.nombre}`}>
      <p className="terr-ventana-ceja">{territorio.nivel === "entidad" ? "FICHA ESTATAL" : "FICHA MUNICIPAL · ZACATECAS"}</p>
      <h2>{territorio.nombre}</h2>
      <dl className="terr-resumen">
        <div>
          <dt>{poblacion ? poblacion.indicador.nombre : "Población"}</dt>
          <dd>{poblacion ? formatearValor(poblacion.valor, poblacion.indicador.unidad) : "sin dato"}</dd>
        </div>
        <div>
          <dt>Superficie</dt>
          <dd>{formatearSuperficie(territorio.area_km2)}</dd>
        </div>
        <div>
          <dt>Localidades</dt>
          <dd>{territorio.localidades === null ? "sin dato" : formatearValor(String(territorio.localidades), "conteo")}</dd>
        </div>
        {esMunicipio && <Gobierna api={api} cvegeo={territorio.cvegeo} />}
      </dl>
      {esMunicipio && navegar && (
        <button
          type="button"
          className="dis-boton dis-boton-suave terr-resumen-informativo"
          onClick={() =>
            navegar(rutaEntregable({ tipo: "resumen_informativo", cvegeo: territorio.cvegeo, nombre: territorio.nombre }))
          }
        >
          Resumen informativo
        </button>
      )}
      {esMunicipio && (
        <LoQueDestaca api={api} cvegeo={territorio.cvegeo} campanaId={campanaId} ambitoDe={ambitoDe} irA={setPestana} />
      )}
      {ambitos.length === 0 && <p className="texto-2">Este territorio aún no tiene cifras cargadas.</p>}
      {ambitos.length > 0 && (
        <div className="terr-panel-busqueda terr-ficha-busqueda" role="search">
          <Icono nombre="buscar" tamano={16} />
          <label htmlFor="terr-buscar-cifra" className="sr-only">
            Buscar una cifra en la ficha
          </label>
          <input
            id="terr-buscar-cifra"
            type="search"
            placeholder="Busca una cifra: frijol, internet, escolaridad…"
            autoComplete="off"
            value={busqueda}
            onChange={(e) => buscar(e.target.value)}
            onKeyDown={(e) => e.key === "Escape" && buscar("")}
          />
        </div>
      )}
      {buscando && (
        <div className="terr-pestana" aria-label="Cifras encontradas" role="region">
          <p className="texto-2" role="status">
            {cuantas === 0
              ? "Sin coincidencias en la ficha."
              : cuantas === 1
                ? "1 cifra"
                : cuantas > tope
                  ? `${cuantas} cifras; se muestran las primeras ${tope}`
                  : `${cuantas} cifras`}
          </p>
          {visibles.map((a) =>
            a.temas.map((t) => (
              <section key={`${a.clave}/${t.clave}`} aria-label={`${a.nombre} · ${t.nombre}`}>
                <h3>
                  <small className="terr-ficha-ambito">{a.nombre} · </small>
                  {t.nombre}
                </h3>
                {t.cifras.map((c) => (
                  <CifraFicha key={c.dato_id} api={api} cifra={c} nombre={territorio.nombre} totales={totales} />
                ))}
              </section>
            )),
          )}
          {cuantas > tope && (
            <button type="button" className="dis-boton dis-boton-suave" onClick={() => setTope((t) => t + TOPE_BUSQUEDA)}>
              Ver {Math.min(TOPE_BUSQUEDA, cuantas - tope)} más
            </button>
          )}
        </div>
      )}
      {!buscando && (ambitos.length > 0 || esMunicipio) && (
        <Tabs.Root value={pestana} onValueChange={setPestana}>
          <Tabs.List className="terr-pestanas" aria-label="Ámbitos de la ficha">
            {ambitos.map((a) => (
              <Tabs.Trigger key={a.clave} value={a.clave}>
                {a.nombre}
              </Tabs.Trigger>
            ))}
            {esMunicipio && <Tabs.Trigger value={PESTANA_DISCURSO}>Lo que se dice</Tabs.Trigger>}
            {esMunicipio && <Tabs.Trigger value={PESTANA_DEMANDA}>Lo que se pide</Tabs.Trigger>}
            {esMunicipio && <Tabs.Trigger value={PESTANA_VISITAS}>Visitas</Tabs.Trigger>}
          </Tabs.List>
          {ambitos.map((a) => {
            const notas = [...new Set(a.temas.flatMap((t) => t.cifras.map((c) => c.nota_metodologia)).filter(Boolean))]
            return (
              <Tabs.Content key={a.clave} value={a.clave} className="terr-pestana">
                {a.temas.map((t) => (
                  <section key={t.clave} aria-label={t.nombre}>
                    <h3>{t.nombre}</h3>
                    {t.cifras.map((c) => (
                      <CifraFicha key={c.dato_id} api={api} cifra={c} nombre={territorio.nombre} totales={totales} />
                    ))}
                  </section>
                ))}
                {notas.map((n) => (
                  <p key={n} className="terr-nota">
                    Nota de metodología: {n}
                  </p>
                ))}
              </Tabs.Content>
            )
          })}
          {esMunicipio && (
            <Tabs.Content value={PESTANA_DISCURSO} className="terr-pestana">
              <LoQueSeDice api={api} cvegeo={territorio.cvegeo} nombre={territorio.nombre} abrir={setEvidencia} />
            </Tabs.Content>
          )}
          {esMunicipio && (
            <Tabs.Content value={PESTANA_DEMANDA} className="terr-pestana">
              <LoQueSePide api={api} cvegeo={territorio.cvegeo} nombre={territorio.nombre} abrir={setEvidencia} />
            </Tabs.Content>
          )}
          {esMunicipio && (
            <Tabs.Content value={PESTANA_VISITAS} className="terr-pestana">
              <Visitas api={api} cvegeo={territorio.cvegeo} nombre={territorio.nombre} abrir={setEvidencia} campanaId={campanaId} />
            </Tabs.Content>
          )}
        </Tabs.Root>
      )}
      {evidencia && (
        <VisorEvidencia
          key={`${evidencia.tipo}/${evidencia.clave}`}
          api={api}
          inicial={evidencia}
          cerrar={() => setEvidencia(null)}
        />
      )}
    </section>
  )
}
