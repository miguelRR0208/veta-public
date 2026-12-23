import type { MouseEvent } from "react"

import { RUTAS } from "../../navegacion/rutas"

interface Props {
  actual: string | null
  navegar: (ruta: string) => void
  /** Barra plegada (C-39): solo se ve el icono, así que cada enlace lleva su nombre como ayuda emergente. */
  conAyuda?: boolean
}

const SECCIONES = [
  { clave: "trabajo", titulo: "Espacio de trabajo" },
  { clave: "gestion", titulo: "Gestión (panel)" },
] as const

/** Iconos de trazo propios (24×24, decorativos): el nombre del enlace siempre está en su texto. */
const ICONOS: Record<string, string> = {
  "/": "M4 4h7v9H4zM13 4h7v5h-7zM13 11h7v9h-7zM4 15h7v5H4z",
  "/territorial": "M12 21s-6-5.6-6-10a6 6 0 1 1 12 0c0 4.4-6 10-6 10zM12 9a2 2 0 1 1 0 4 2 2 0 0 1 0-4z",
  "/comparar": "M5 4h5v16H5zM14 9h5v11h-5z",
  "/gira": "M6 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM18 7a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM8 17h7a3 3 0 0 0 0-6H9a3 3 0 0 1 0-6h7",
  "/demanda": "M4 5h16v11H9l-5 4V5z",
  "/entorno": "M9 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM3 20a6 6 0 0 1 12 0M16 5a3 3 0 0 1 0 6M18 14a6 6 0 0 1 3 6",
  "/encuestas": "M5 20V11M10 20V5M15 20v-7M20 20V8M3 20h18",
  "/hallazgos": "M10 6h10M10 12h10M10 18h10M4 6l1 1 2-2M4 12l1 1 2-2M4 18l1 1 2-2",
  "/entregables": "M7 3h7l5 5v13H7zM14 3v5h5M12 11v6M9.5 14.5L12 17l2.5-2.5",
  "/captura": "M4 20h4L19 9l-4-4L4 16v4zM13 7l4 4",
  "/admin/plataforma/campana/": "M4 7h10M18 7h2M4 17h2M10 17h10M16 5v4M8 15v4",
  "/admin/": "M5 6c0-1.7 3.1-3 7-3s7 1.3 7 3-3.1 3-7 3-7-1.3-7-3zM5 6v12c0 1.7 3.1 3 7 3s7-1.3 7-3V6M5 12c0 1.7 3.1 3 7 3s7-1.3 7-3",
  "/admin/plataforma/bitacoraorm/": "M12 21a9 9 0 1 1 0-18 9 9 0 0 1 0 18zM12 7v5l3 2",
}

function IconoNav({ ruta }: { ruta: string }) {
  return (
    <svg
      className="nav-icono"
      aria-hidden="true"
      focusable="false"
      width="20"
      height="20"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={ICONOS[ruta] ?? "M5 12h14"} />
    </svg>
  )
}

export function Navegacion({ actual, navegar, conAyuda = false }: Props) {
  const alPulsar = (ruta: string) => (evento: MouseEvent<HTMLAnchorElement>) => {
    if (evento.metaKey || evento.ctrlKey || evento.shiftKey || evento.button !== 0) return
    evento.preventDefault()
    navegar(ruta)
  }

  return (
    <nav aria-label="Navegación principal" className="navegacion">
      {SECCIONES.map((seccion) => (
        <div key={seccion.clave} className="nav-grupo">
          <p className="nav-seccion">{seccion.titulo}</p>
          <ul>
            {RUTAS.filter((r) => r.seccion === seccion.clave).map((r) => (
              <li key={r.ruta}>
                {r.panel ? (
                  <a className="nav-enlace" href={r.ruta} title={conAyuda ? `${r.titulo} (se abre en el panel)` : undefined}>
                    <IconoNav ruta={r.ruta} />
                    <span className="nav-texto">{r.titulo}</span>
                    <span className="nav-externo" aria-label="(se abre en el panel)">
                      ↗
                    </span>
                  </a>
                ) : (
                  <a
                    className="nav-enlace"
                    href={r.ruta}
                    onClick={alPulsar(r.ruta)}
                    aria-current={actual === r.ruta ? "page" : undefined}
                    title={conAyuda ? r.titulo : undefined}
                  >
                    <IconoNav ruta={r.ruta} />
                    <span className="nav-texto">{r.titulo}</span>
                  </a>
                )}
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  )
}
