import "@fontsource/dm-sans/400.css"
import "@fontsource/dm-sans/500.css"
import "@fontsource/dm-sans/700.css"
import "@fontsource/manrope/700.css"
import "@fontsource/manrope/800.css"
import "./estilos/index.css"

import { StrictMode } from "react"
import { createRoot } from "react-dom/client"

import { App } from "./App"

const raiz = document.getElementById("raiz")
if (!raiz) throw new Error("Falta el elemento #raiz en index.html")

createRoot(raiz).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
