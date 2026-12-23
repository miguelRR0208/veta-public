/** «De dónde sale este dato» (RT-02): botón con globo que lee el origen del dato al abrirse. Lo usan la ficha y «Mi estado». */
import { Popover } from "radix-ui"
import { useState } from "react"

import type { crearCliente } from "../../api/cliente"
import { useDato } from "../datos"
import { formatearFecha } from "../formato"
import { Icono } from "../Icono"
import "../territorial.css"

type Api = ReturnType<typeof crearCliente>

export function OrigenDato({ api, datoId }: { api: Api; datoId: number }) {
  const [abierto, setAbierto] = useState(false)
  const lectura = useDato(api, abierto ? datoId : null)
  const dato = lectura?.estado === "listo" ? lectura.datos : null
  return (
    <Popover.Root open={abierto} onOpenChange={setAbierto}>
      <Popover.Trigger className="terr-origen-boton" aria-label="De dónde sale este dato" title="De dónde sale este dato">
        <Icono nombre="info" tamano={16} />
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content className="terr-origen superficie" role="dialog" aria-label="De dónde sale este dato" sideOffset={6} collisionPadding={12}>
          <h3>De dónde sale este dato</h3>
          {lectura?.estado === "cargando" && <p>Leyendo…</p>}
          {lectura?.estado === "error" && <p className="aviso aviso-critico">No se pudo leer el origen del dato.</p>}
          {dato && (
            <dl>
              <dt>Fuente</dt>
              <dd>
                {dato.fuente ? `${dato.fuente.institucion}${dato.fuente.siglas ? ` (${dato.fuente.siglas})` : ""}` : "sin dato"}
              </dd>
              <dt>Licencia</dt>
              <dd>{dato.fuente?.licencia ?? "sin dato"}</dd>
              <dt>Conjunto</dt>
              <dd>{dato.archivo?.conjunto ?? "sin dato"}</dd>
              <dt>Archivo</dt>
              <dd>{dato.archivo?.nombre_original ?? "sin dato"}</dd>
              <dt>Huella SHA-256</dt>
              <dd title={dato.archivo?.sha256}>{dato.archivo ? `${dato.archivo.sha256.slice(0, 12)}…` : "sin dato"}</dd>
              <dt>Publicación</dt>
              <dd>{formatearFecha(dato.archivo?.fecha_publicacion)}</dd>
              <dt>Corte</dt>
              <dd>{formatearFecha(dato.archivo?.fecha_corte)}</dd>
              <dt>Obtenido</dt>
              <dd>{formatearFecha(dato.archivo?.fecha_obtencion.slice(0, 10))}</dd>
              <dt>Metodología</dt>
              <dd>{dato.metodologia.version}</dd>
            </dl>
          )}
          <Popover.Close className="terr-ventana-cerrar" aria-label="Cerrar">
            <Icono nombre="cerrar" tamano={16} />
          </Popover.Close>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  )
}
