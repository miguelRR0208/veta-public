/**
 * Entrada de la página de impresión (`imprimir.html`, E5, sesión 3; ADR-007). La abre Chromium en el
 * trabajador, sin red ni sesión, con los datos ya inyectados en `window.__VETA_IMPRESION__`. Al terminar de
 * dibujar y cargar las tipografías marca `<body data-listo="si">`: el exportador espera esa señal.
 */
import "@fontsource/dm-sans/400.css"
import "@fontsource/dm-sans/500.css"
import "@fontsource/dm-sans/700.css"
import "@fontsource/manrope/700.css"
import "@fontsource/manrope/800.css"
import "../estilos/index.css"
import "./impresion.css"

import { StrictMode } from "react"
import { createRoot } from "react-dom/client"

import { leerDatos } from "./datos"
import { Impresion } from "./Impresion"

const raiz = document.getElementById("raiz")
if (!raiz) throw new Error("Falta el elemento #raiz en imprimir.html")

const datos = leerDatos(window as { __VETA_IMPRESION__?: unknown })
const listo = () => {
  document.body.dataset.listo = "si"
}

createRoot(raiz).render(
  <StrictMode>
    {datos ? (
      <Impresion datos={datos} alTerminar={listo} />
    ) : (
      <p role="alert" ref={listo}>
        No llegaron los datos del entregable.
      </p>
    )}
  </StrictMode>,
)
