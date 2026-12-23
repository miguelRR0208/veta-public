/**
 * Arranque de MapLibre para el mapa local: el protocolo `pmtiles://` (peticiones por rangos a /tiles) y la
 * dirección del worker. MapLibre 6 busca su worker junto a su propio módulo; con Vite ese archivo no se
 * publica solo, así que se importa como recurso (`?url`) y se le indica a MapLibre.
 */
import { addProtocol, setWorkerUrl } from "maplibre-gl"
import urlWorker from "maplibre-gl/dist/maplibre-gl-worker.mjs?url"
import { Protocol } from "pmtiles"

let registrado = false

export function registrarPmtiles(): void {
  if (registrado) return
  setWorkerUrl(urlWorker)
  const protocolo = new Protocol()
  addProtocol("pmtiles", protocolo.tile)
  registrado = true
}
