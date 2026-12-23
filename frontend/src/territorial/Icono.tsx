/** Íconos de trazo de la vista territorial (SVG propios, 24×24, decorativos: el texto lo da aria-label). */
const TRAZOS = {
  menu: "M4 7h16M4 12h16M4 17h16",
  cerrar: "M6 6l12 12M18 6L6 18",
  buscar: "M11 18a7 7 0 1 1 0-14 7 7 0 0 1 0 14zm5-2l4 4",
  norte: "M12 3l4 9h-8l4-9zm0 18l-4-9h8l-4 9",
  estilo: "M3 6l6-2 6 2 6-2v14l-6 2-6-2-6 2V6zm6-2v14m6-12v14",
  relieve: "M3 19l6-10 4 6 3-4 5 8H3z",
  limites: "M4 5h7v6H4zM13 5h7v9h-7zM4 13h7v6H4zM13 16h7v3h-7z",
  centrar: "M12 8a4 4 0 1 1 0 8 4 4 0 0 1 0-8zM12 2v4M12 18v4M2 12h4M18 12h4",
  tabla: "M4 5h16v14H4zM4 10h16M4 15h16M10 5v14",
  limpiar: "M5 7h14M9 7V4h6v3m-8 0l1 13h8l1-13",
  capas: "M12 3l9 5-9 5-9-5 9-5zm-9 9l9 5 9-5M3 16l9 5 9-5",
  info: "M12 11v6M12 7.5v.5M12 21a9 9 0 1 1 0-18 9 9 0 0 1 0 18z",
  flecha: "M9 6l6 6-6 6",
  abajo: "M6 9l6 6 6-6",
  cifras: "M5 20V11M10 20V5M15 20v-7M20 20V8M3 20h18",
  distritos:"M4 4h5M15 4h5v5M20 15v5h-5M9 20H4v-5M4 9V4M12 4v4M12 16v4M4 12h4M16 12h4",
} as const

export type NombreIcono = keyof typeof TRAZOS

export function Icono({ nombre, tamano = 18 }: { nombre: NombreIcono; tamano?: number }) {
  return (
    <svg
      aria-hidden="true"
      focusable="false"
      width={tamano}
      height={tamano}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={TRAZOS[nombre]} />
    </svg>
  )
}
