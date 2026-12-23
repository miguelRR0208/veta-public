/** Íconos de línea de «Mi estado» (trazos propios de la maqueta v3, sin biblioteca). Siempre decorativos. */

const TRAZOS: Record<string, string> = {
  lupa: "M11 4a7 7 0 100 14 7 7 0 000-14zM20 20l-4-4",
  estrella: "M12 3l2.6 5.6 6 .7-4.5 4.1 1.3 6L12 16.5l-5.4 2.9 1.3-6L3.4 9.3l6-.7z",
  maletin: "M4 8h16v11H4zM9 8V5h6v3M4 13h16",
  moneda: "M12 4a8 8 0 100 16 8 8 0 000-16zM12 7v10M14.5 9.5c-.5-1-4.5-1.3-4.5 1 0 2.2 4.5 1 4.5 3.2 0 2-4 1.8-4.8.5",
  escudo: "M12 3l7 3v5c0 5-3.5 8-7 10-3.5-2-7-5-7-10V6z",
  doc: "M6 3h9l4 4v14H6zM14 3v5h5M9 13h7M9 17h7",
  libro: "M4 5c3-1 6-1 8 1 2-2 5-2 8-1v13c-3-1-6-1-8 1-2-2-5-2-8-1zM12 6v13",
  escuela: "M3 10l9-5 9 5-9 5zM7 12.5V17c2 2 8 2 10 0v-4.5",
  cruz: "M9 4h6v5h5v6h-5v5H9v-5H4V9h5z",
  corazon: "M12 20s-7-4.5-7-10a4 4 0 017-2.5A4 4 0 0119 10c0 5.5-7 10-7 10z",
  entra: "M12 4v12M7 11l5 5 5-5M4 20h16",
  sale: "M12 16V4M7 9l5-5 5 5M4 20h16",
  personas: "M9 11a3 3 0 100-6 3 3 0 000 6zM3 20c0-3.5 2.5-6 6-6s6 2.5 6 6M17 11a2.5 2.5 0 100-5M16 14c3 0 5 2 5 5",
  casa: "M4 11l8-7 8 7v9H4zM10 20v-6h4v6",
  abajo: "M6 9l6 6 6-6",
  arriba: "M6 15l6-6 6 6",
}

export function Icono({ nombre }: { nombre: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d={TRAZOS[nombre] ?? TRAZOS.doc} />
    </svg>
  )
}
