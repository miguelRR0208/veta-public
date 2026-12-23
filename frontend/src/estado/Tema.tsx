import type { Lectura } from "../territorial/datos"
import { type Api, contarTarjetas, graficas, type Seccion, type TemaIndice } from "./datos"
import { Icono } from "./iconos"
import { Tarjeta } from "./Tarjeta"

interface Props {
  tema: TemaIndice
  abierto: boolean
  alternar: () => void
  seccion: Lectura<Seccion> | null
  reintentar: () => void
  /** Registra la sección en el observador único de la página (carga diferida). */
  observar: (elemento: HTMLElement | null) => void
  api: Api
  /** Para «Ver en el mapa»; sin él los enlaces abren la página completa. */
  navegar?: (ruta: string) => void
}

/** Un tema plegable: ícono con el color del tema, ámbito, subtemas en bandas y sus tarjetas. */
export function Tema({ tema, abierto, alternar, seccion, reintentar, observar, api, navegar }: Props) {
  const total = contarTarjetas(tema)
  const conDatos = tema.subtemas.reduce((n, st) => n + st.tarjetas.filter((t) => t.con_datos).length, 0)
  return (
    <section
      ref={observar}
      id={tema.clave}
      data-tema={tema.clave}
      className={`est-tema t-${tema.clave}${abierto ? "" : " cerrado"}`}
      aria-labelledby={`est-h-${tema.clave}`}
    >
      <header className="est-tema-cab">
        <span className="est-tema-ico" aria-hidden="true">
          <Icono nombre={tema.icono} />
        </span>
        <div>
          {tema.ambito && <p className="est-rel">{tema.ambito}</p>}
          <h2 id={`est-h-${tema.clave}`}>{tema.titulo}</h2>
          <p className="est-entrada">
            {tema.resumen
              ? tema.resumen.texto
              : conDatos === 0
                ? `Sus ${graficas(total)} esperan su fuente: todavía no hay datos cargados de este tema.`
                : conDatos === total
                  ? `${graficas(total)} con datos.`
                  : `${conDatos} de ${graficas(total)} con datos; las demás esperan su fuente.`}
          </p>
          {!abierto && (
            <ul className="est-tema-resumen">
              {tema.subtemas.map((st) => (
                <li key={st.clave}>{st.titulo}</li>
              ))}
            </ul>
          )}
        </div>
        <button type="button" className="est-btn-tema" aria-expanded={abierto} aria-controls={`est-c-${tema.clave}`} onClick={alternar}>
          <Icono nombre="abajo" />
          <span>{abierto ? "Contraer" : "Ver gráficas"}</span>
        </button>
      </header>
      <div className="est-tema-cuerpo" id={`est-c-${tema.clave}`} hidden={!abierto}>
        {abierto &&
          tema.subtemas.map((st) => (
            <div key={st.clave}>
              <div className="est-banda" id={st.clave}>
                <span className="est-banda-ico" aria-hidden="true">
                  <Icono nombre={st.icono} />
                </span>
                <div>
                  <h3>{st.titulo}</h3>
                  {st.descripcion && <p>{st.descripcion}</p>}
                </div>
                <span className="est-banda-n">{graficas(st.tarjetas.length)}</span>
              </div>
              <div className="est-fila">
                {st.tarjetas.map((t) => (
                  <Tarjeta key={t.clave} tema={tema.clave} indice={t} seccion={seccion} reintentar={reintentar} api={api} navegar={navegar} />
                ))}
              </div>
            </div>
          ))}
      </div>
    </section>
  )
}
