import { type PointerEvent, useEffect, useMemo, useRef, useState } from "react"

import type { Lectura } from "../territorial/datos"
import { formatearFecha } from "../territorial/formato"
import type { Indice, MapaPoblacion, Titular } from "./datos"
import { cifraGrande, cifraTitular, enMiles } from "./formato"
import { porValor, proyectar, type Trazo } from "./minimapa"

/** Portada de «Mi estado»: siempre oscura, con la población, el minimapa por municipio y el mosaico. */
export function Portada({ indice, mapa }: { indice: Indice; mapa: Lectura<MapaPoblacion> | null }) {
  const poblacion = indice.poblacion
  const grande = poblacion ? cifraGrande(poblacion.valor) : null
  const titulares = indice.temas.flatMap((t) => (t.titular ? [{ tema: t.titulo, titular: t.titular }] : []))
  return (
    <header className="est-portada">
      <div className="est-p-rejilla">
        <div>
          <p className="est-ceja">
            <b>Mi estado</b>
            <span>Datos públicos</span>
          </p>
          <h2 className="est-nombre">
            {indice.entidad.nombre}
            <span className="est-punto" aria-hidden="true">
              .
            </span>
          </h2>
          <p className="est-bajada">
            El estado en cifras, tema por tema. Cada dato lleva su fuente y su fecha de corte. Las encuestas del INEGI son
            representativas por estado, no por municipio.
          </p>
          {poblacion && grande ? (
            <div className="est-prota">
              <div className="est-prota-n">{grande.numero}</div>
              <div className="est-prota-u">
                {grande.escala ? `${grande.escala} de habitantes` : "habitantes"}
                <small>
                  Población total del estado, {poblacion.periodo} ({grande.completo})
                </small>
              </div>
              <p className="est-fte est-prota-fte">
                {poblacion.fuente ?? "Fuente sin siglas"} · corte al {formatearFecha(poblacion.fecha_corte)}
              </p>
            </div>
          ) : (
            <p className="est-bajada est-prota">La población del estado todavía no está cargada.</p>
          )}
          <div className="est-hecho">
            <div className="est-hecho-n">{indice.entidad.municipios}</div>
            <p>
              <b>municipios</b>Conteo del catálogo territorial de VETA (Marco Geoestadístico del INEGI).
            </p>
          </div>
        </div>
        <Minimapa mapa={mapa} />
      </div>
      {titulares.length > 0 && (
        <ul className="est-mosaico" aria-label="Cifras titulares del estado">
          {titulares.map(({ tema, titular }, i) => (
            <Casilla key={tema} tema={tema} titular={titular} tamano={TAMANOS[i % TAMANOS.length] ?? ""} />
          ))}
        </ul>
      )}
    </header>
  )
}

const TAMANOS = ["grande", "", "", "chico", "grande", "", "", "chico"]

function Casilla({ tema, titular, tamano }: { tema: string; titular: Titular; tamano: string }) {
  const { valor, unidad } = cifraTitular(titular)
  const porcentaje = titular.unidad === "porcentaje" ? Math.max(0, Math.min(100, Number(titular.valor))) : null
  return (
    <li className={`est-dato ${tamano}`}>
      <div className="est-dato-et">{tema}</div>
      <div className="est-dato-v">
        {valor}
        {unidad && <small>{unidad}</small>}
      </div>
      <div className="est-dato-cmp">{titular.etiqueta}</div>
      {porcentaje !== null && (
        <div className="est-dato-micro" aria-hidden="true">
          <div className="est-progreso">
            <i style={{ width: `${porcentaje}%` }} />
          </div>
          <div className="est-escala">
            <span>0</span>
            <span>100 %</span>
          </div>
        </div>
      )}
      <div className="est-fte est-dato-fte">
        {titular.fuente ?? "Fuente sin siglas"} · {titular.periodo}
        {titular.es_reserva && " · cifra provisional del tema"}
      </div>
    </li>
  )
}

const CLASES = ["q1", "q2", "q3", "q4", "q5"]

function Minimapa({ mapa }: { mapa: Lectura<MapaPoblacion> | null }) {
  const caja = useRef<HTMLDivElement>(null)
  const [sobre, setSobre] = useState<{ trazo: Trazo; x: number; y: number } | null>(null)
  const datos = mapa?.estado === "listo" ? mapa.datos : null
  const proyectado = useMemo(() => (datos ? proyectar(datos) : null), [datos])

  useEffect(() => {
    if (!sobre) return
    const quitar = (e: globalThis.PointerEvent) => {
      if (!caja.current?.contains(e.target as Node)) setSobre(null)
    }
    document.addEventListener("pointerdown", quitar)
    return () => document.removeEventListener("pointerdown", quitar)
  }, [sobre])

  if (mapa === null || mapa.estado === "cargando")
    return (
      <div className="est-mapa-caja">
        <div className="est-mapa-espera" role="status">
          Cargando el mapa…
        </div>
      </div>
    )
  if (!proyectado || proyectado.trazos.length === 0)
    return (
      <div className="est-mapa-caja">
        <p className="est-mapa-espera" role="status">
          No se pudo cargar el mapa por municipio.
        </p>
      </div>
    )

  const ver = (trazo: Trazo) => (e: PointerEvent<SVGPathElement>) => {
    const r = caja.current?.getBoundingClientRect()
    if (r) setSobre({ trazo, x: e.clientX - r.left, y: Math.max(44, e.clientY - r.top) })
  }
  const conValor = proyectado.trazos.flatMap((t) => (t.valor === null ? [] : [t.valor]))
  const meta = datos?.metadatos
  const titulo = `${meta?.indicador.nombre ?? "Población"} por municipio`
  return (
    <div className="est-mapa-caja">
      <div className="est-mapa-lienzo" ref={caja}>
        <svg
          className="est-mapa"
          viewBox={`0 0 ${proyectado.ancho} ${proyectado.alto}`}
          role="img"
          aria-label={`Mapa de ${titulo.toLowerCase()}. La tabla que sigue trae los valores.`}
          onPointerLeave={(e) => e.pointerType === "mouse" && setSobre(null)}
        >
          {proyectado.trazos.map((t) => (
            <path
              key={t.cvegeo}
              d={t.d}
              className={t.clase === null ? "q0" : (CLASES[Math.min(t.clase, 4)] ?? "q0")}
              onPointerMove={ver(t)}
              onPointerDown={ver(t)}
            />
          ))}
          {sobre && <path d={sobre.trazo.d} className="sobre" />}
        </svg>
        {sobre && (
          <div className="est-globo" style={{ left: sobre.x, top: sobre.y }} aria-hidden="true">
            <b>{sobre.trazo.nombre}</b>
            {sobre.trazo.valor === null ? "Sin dato" : `${sobre.trazo.valor.toLocaleString("es-MX")} habitantes`}
          </div>
        )}
      </div>
      {conValor.length > 0 && (
        <div className="est-leyenda" aria-hidden="true">
          <span>{enMiles(Math.min(...conValor))}</span>
          <span className="est-leyenda-esc">
            {CLASES.map((c) => (
              <i key={c} className={c} />
            ))}
          </span>
          <span>{enMiles(Math.max(...conValor))} habitantes</span>
        </div>
      )}
      <p className="est-fte est-mapa-fte">
        {titulo} · {meta?.fuente ?? "Fuente sin siglas"}
        {meta?.periodo ? `, ${meta.periodo}` : ""}
      </p>
      <table className="sr-only">
        <caption>
          {titulo}
          {meta?.periodo ? `, ${meta.periodo}` : ""}
        </caption>
        <thead>
          <tr>
            <th scope="col">Municipio</th>
            <th scope="col">Habitantes</th>
          </tr>
        </thead>
        <tbody>
          {porValor(proyectado.trazos).map((t) => (
            <tr key={t.cvegeo}>
              <th scope="row">{t.nombre}</th>
              <td>{t.valor === null ? "Sin dato" : t.valor.toLocaleString("es-MX")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
