/**
 * Panel de capas del mapa (UI-03, E7 Sesión 4): un botón que abre el panel (decisión de Lamama,
 * 2026-11-08), no un panel fijo. Cada capa tiene su interruptor, su opacidad y su ficha ⓘ con
 * definición, fuente y versión. Las capas que el cliente no conoce no se pueden poner en el mapa
 * y se dice así, sin inventarles una vista.
 */
import { Dialog } from "radix-ui"
import { useState } from "react"

import { Icono } from "./Icono"
import {
  agruparCapas,
  NOMBRE_AMBITO,
  nombreDeCapa,
  vistaDeCapa,
  type CapaTesela,
} from "./capas"

interface Props {
  abierto: boolean
  alCerrar: () => void
  /** null mientras se lee; vacío si todavía no hay teselas generadas. */
  capas: CapaTesela[] | null
  error: boolean
  visibles: Record<string, boolean>
  opacidades: Record<string, number>
  alCambiarVisible: (capa: string, visible: boolean) => void
  alCambiarOpacidad: (capa: string, opacidad: number) => void
}

export function PanelCapas({ abierto, alCerrar, capas, error, visibles, opacidades, alCambiarVisible, alCambiarOpacidad }: Props) {
  const [infoDe, setInfoDe] = useState<CapaTesela | null>(null)
  const porNombre = new Map((capas ?? []).map((c) => [c.capa, c]))
  const grupos = capas ? agruparCapas(capas.map((c) => c.capa)) : []
  const infoVista = infoDe ? vistaDeCapa(infoDe) : null

  return (
    <>
      <Dialog.Root
        open={abierto}
        onOpenChange={(abrir) => {
          if (!abrir) alCerrar()
        }}
      >
        <Dialog.Portal>
          <Dialog.Overlay className="menu-fondo" />
          <Dialog.Content className="capas-panel superficie" aria-describedby={undefined}>
            <Dialog.Title>Capas del mapa</Dialog.Title>
            <p className="texto-2">Teselas generadas en el servidor, por ámbito. El interruptor las pone o las quita del mapa.</p>
            {error && (
              <p className="aviso aviso-critico" role="alert">
                No se pudieron leer las capas.
              </p>
            )}
            {!error && capas === null && (
              <p className="texto-2" role="status">
                Cargando capas…
              </p>
            )}
            {!error && capas?.length === 0 && <p className="texto-2">Todavía no hay teselas generadas.</p>}
            {grupos.map((grupo) => (
              <section key={grupo.ambito} className="capas-grupo">
                <h3>{NOMBRE_AMBITO[grupo.ambito] ?? grupo.ambito}</h3>
                <ul>
                  {grupo.capas.map((nombre) => {
                    const capa = porNombre.get(nombre)
                    if (!capa) return null
                    const vista = vistaDeCapa(capa)
                    const visible = visibles[nombre] ?? false
                    return (
                      <li key={nombre} className="capas-fila">
                        <label className="capas-interruptor">
                          <input
                            type="checkbox"
                            checked={visible}
                            disabled={!vista}
                            onChange={(e) => alCambiarVisible(nombre, e.target.checked)}
                          />
                          <span>{nombreDeCapa(nombre)}</span>
                        </label>
                        {!vista && <small className="texto-2">sin vista en el mapa</small>}
                        <label className="capas-opacidad">
                          <span>Opacidad</span>
                          <input
                            type="range"
                            min={0}
                            max={100}
                            step={5}
                            aria-label={`Opacidad de ${nombreDeCapa(nombre)}`}
                            value={opacidades[nombre] ?? 70}
                            disabled={!vista || !visible}
                            onChange={(e) => alCambiarOpacidad(nombre, Number(e.target.value))}
                          />
                          <output>{opacidades[nombre] ?? 70} %</output>
                        </label>
                        <button
                          type="button"
                          className="capas-info"
                          aria-label={`De dónde sale la capa de ${nombreDeCapa(nombre)}`}
                          onClick={() => setInfoDe(capa)}
                        >
                          <Icono nombre="info" tamano={16} />
                        </button>
                      </li>
                    )
                  })}
                </ul>
              </section>
            ))}
            <Dialog.Close className="boton-cerrar">Cerrar</Dialog.Close>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      <Dialog.Root open={infoDe !== null} onOpenChange={(abrir) => !abrir && setInfoDe(null)}>
        <Dialog.Portal>
          <Dialog.Overlay className="menu-fondo" />
          <Dialog.Content className="capas-ficha superficie" aria-describedby={undefined}>
            {infoDe && (
              <>
                <Dialog.Title>{nombreDeCapa(infoDe.capa)}</Dialog.Title>
                <p>{infoVista?.definicion ?? "El cliente no conoce esta capa: no se puede poner en el mapa."}</p>
                <p>
                  Fuente: {infoDe.fuente} · {infoDe.licencia}
                </p>
                <p>Origen: {infoDe.origen}</p>
                <p>Versión {infoDe.version_id}</p>
                <p className="texto-2">La fecha de corte de la versión no viene en /api/capas: se muestra la versión.</p>
              </>
            )}
            <Dialog.Close className="boton-cerrar">Cerrar</Dialog.Close>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </>
  )
}
