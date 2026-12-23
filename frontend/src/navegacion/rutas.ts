/**
 * Pantallas de la SPA (UI-01 a UI-15) y del panel (UI-02, UI-11, UI-13). En E0 todas son marcadores: cada
 * una dice en qué etapa se construye. Navegación de FIGMA. Desde el 5 nov, «Electoral» (UI-06) es una capa
 * del mapa de «Inteligencia territorial» (UI-03); la ruta /electoral se conserva y abre esa capa.
 */

export interface Ruta {
  ruta: string
  titulo: string
  ui: string
  etapa: string
  seccion: "trabajo" | "gestion"
  /** Vive en el panel de administración (Django), no en la SPA. */
  panel?: boolean
}

export const RUTAS: readonly Ruta[] = [
  { ruta: "/", titulo: "Panorama general", ui: "UI-01", etapa: "E9", seccion: "trabajo" },
  { ruta: "/territorial", titulo: "Inteligencia territorial", ui: "UI-03", etapa: "E1", seccion: "trabajo" },
  { ruta: "/estado", titulo: "Mi estado", ui: "UI-15", etapa: "E13", seccion: "trabajo" },
  { ruta: "/comparar", titulo: "Comparador", ui: "UI-05", etapa: "E7", seccion: "trabajo" },
  { ruta: "/gira", titulo: "Gira y cobertura", ui: "UI-07", etapa: "E11", seccion: "trabajo" },
  { ruta: "/demanda", titulo: "Dolor y demanda", ui: "UI-14", etapa: "E11", seccion: "trabajo" },
  { ruta: "/entorno", titulo: "Entorno político", ui: "UI-08", etapa: "E8 y E9", seccion: "trabajo" },
  { ruta: "/encuestas", titulo: "Encuestas", ui: "UI-09", etapa: "E8", seccion: "trabajo" },
  { ruta: "/hallazgos", titulo: "Hallazgos", ui: "UI-10", etapa: "E5", seccion: "trabajo" },
  { ruta: "/entregables", titulo: "Entregables", ui: "UI-12", etapa: "E5", seccion: "trabajo" },
  { ruta: "/captura", titulo: "Captura del discurso", ui: "UI-11", etapa: "E10", seccion: "trabajo" },
  { ruta: "/admin/plataforma/campana/", titulo: "Configuración de campaña", ui: "UI-02", etapa: "E4", seccion: "gestion", panel: true },
  { ruta: "/admin/", titulo: "Centro de datos", ui: "UI-11", etapa: "E1", seccion: "gestion", panel: true },
  { ruta: "/admin/plataforma/bitacoraorm/", titulo: "Bitácora", ui: "UI-13", etapa: "E0", seccion: "gestion", panel: true },
]

/** /electoral ya no es una pantalla aparte: abre el mapa único en la capa «Resultados». */
export function esRutaElectoral(ruta: string): boolean {
  return sinConsulta(ruta).replace(/\/+$/, "") === "/electoral"
}

/** La ruta sin la consulta (`?…`): los accesos directos de E5 prellenan las pantallas por la consulta. */
export function sinConsulta(ruta: string): string {
  return ruta.split("?")[0] ?? ruta
}

export function buscarRuta(ruta: string): Ruta | null {
  const base = sinConsulta(ruta)
  const limpia = base.length > 1 ? base.replace(/\/+$/, "") : base
  return RUTAS.find((r) => !r.panel && r.ruta === limpia) ?? null
}

export function urlInicioSesion(regreso: string): string {
  return `/admin/login/?next=${encodeURIComponent(regreso)}`
}

