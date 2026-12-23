"""Unidad: caso de uso «importar el paquete de discurso», con piezas falsas.

Comprueba el orden y las decisiones: solo importa versiones del conjunto de discurso, es idempotente,
siembra los actores que faltan antes de validar, registra la carga con sus incidencias y publica el
evento que sigue la cadena (entorno → gira → hallazgos). Todo el contenido es sintético.
"""

from collections.abc import Mapping
from contextlib import contextmanager
from typing import Any

import pytest

from veta.compartido.eventos import EventoDominio
from veta.entorno.aplicacion.importar_discurso import (
    CONJUNTO_DISCURSO,
    EVENTO_DOCUMENTOS_IMPORTADOS,
    VERSION_REGLAS,
    Piezas,
    importar_discurso,
)
from veta.entorno.dominio.anonimizacion import (
    MARCA,
    DiccionarioPublico,
    ResultadoAnonimizacion,
    anonimizar,
    leer_reglas,
)
from veta.ingesta.aplicacion.cargas_externas import IncidenciaExterna, ResultadoCargaExterna
from veta.ingesta.aplicacion.paquetes import PaqueteInvalido, PaqueteLeido
from veta.plataforma.aplicacion.catalogo_actores import (
    ActorDelCatalogo,
    ActorNoValido,
    ActorNuevo,
    ResultadoSiembra,
)

ACTORES_CSV = [
    {
        "actor": "actor_a",
        "nombre": "Actor A",
        "rol": "aspirante",
        "partido": "Partido X",
        "patrones": "actor a|\\ba\\b",
        "tipo": "contendiente",
    },
    {
        "actor": "actor_b",
        "nombre": "Actor B",
        "rol": "inactivo",
        "partido": "",
        "patrones": "actor b",
        "tipo": "contendiente",
    },
]
OPCIONES_CSV = [{"clave": "partido_x", "nombre": "Partido X", "tipo": "partido_coalicion"}]
DOC = {
    "doc_id": "d-1",
    "tipo": "prensa",
    "medio": "Medio A",
    "medio_propio": "no",
    "formato": "nota",
    "fecha": "2026-10-01",
    "titulo": "Un titular",
    "url": "https://a.mx/1",
    "actor_principal": "actor_a",
    "notas": "",
}
AF = {
    "afirmacion_id": "l-001",
    "lote_id": "l",
    "doc_id": "d-1",
    "actor": "actor_a",
    "localizador": "§1",
    "forma": "parafrasis",
    "hablante_confianza": "na",
    "tema": "tema_a",
    "subtema": "",
    "afirmacion": "Dice algo",
    "tipo": "vision",
    "concrecion": "idea_general",
    "municipios": "",
    "municipios_clave": "",
    "actores_mencionados": "",
    "blanco": "",
    "datos_citados": "",
    "notas": "",
    "revisado": "por_verificar_fuente",
}
TABLAS_VACIAS = ("propuestas", "cifras_citadas", "trayectoria", "encuestas", "encuestas_resultados")
REGLAS = leer_reglas([{"tipo": "disparador", "expresion": "la vecina"}])
DICCIONARIO = DiccionarioPublico.crear([], ["Actor A"])


def _paquete(**cambios: Any) -> PaqueteLeido:
    tablas = {
        "catalogos/actores.csv": ACTORES_CSV,
        "catalogos/opciones_encuesta.csv": OPCIONES_CSV,
        "catalogos/temas.csv": [{"tema": "tema_a", "descripcion": "Un tema"}],
        "catalogos/temas_ambitos.csv": [
            {"tema": "tema_a", "ambito_num": "5", "ambito": "Agua y medio ambiente"}
        ],
        "catalogos/blancos.csv": [],
        "catalogos/medios.csv": [],
        "tablas/documentos.csv": [DOC],
        "tablas/afirmaciones.csv": [AF],
        **{f"tablas/{n}.csv": [] for n in TABLAS_VACIAS},
    }
    tablas.update(cambios.pop("tablas", {}))
    textos = {"textos/d-1.txt": "[titular] Un titular\n[§1] Un párrafo.\n", "manifiesto.json": "{}"}
    textos.update(cambios.pop("textos", {}))
    return PaqueteLeido(7, tablas, textos, {k: "h" * 64 for k in [*tablas, *textos]})


class Falsos:
    """Imita a ingesta, plataforma y al repositorio; guarda lo que recibe para comprobarlo."""

    def __init__(self, paquete: PaqueteLeido | Exception | None = None, *, es_discurso: bool = True) -> None:
        self.paquete = paquete if paquete is not None else _paquete()
        self.es_discurso = es_discurso
        self.carga_previa: ResultadoCargaExterna | None = None
        self.llamadas: list[str] = []
        self.sembrados: list[ActorNuevo] = []
        self.cargas: list[dict[str, Any]] = []
        self.eventos: list[EventoDominio] = []
        self.guardado: dict[str, Any] = {}
        self.catalogo = {
            "actor_a": ActorDelCatalogo(1, "actor_a", "Actor A", "contendiente", True),
            "actor_b": ActorDelCatalogo(2, "actor_b", "Actor B", "contendiente", False),
            "partido_x": ActorDelCatalogo(3, "partido_x", "Partido X", "partido_coalicion", True),
        }

    # ---- piezas que el caso de uso recibe
    def piezas(self) -> Piezas:
        return Piezas(
            es_del_conjunto=self._es,
            carga_existente=self._existente,
            leer_paquete=self._leer,
            sembrar=self._sembrar,
            catalogo=lambda: self.catalogo,
            registrar_carga=self._registrar,
            publicar=self.eventos.append,
            repo=self,
            anonimizar=self._anonimizar,
        )

    def _anonimizar(self, texto: str) -> ResultadoAnonimizacion:
        if "anonimizar" not in self.llamadas:
            self.llamadas.append("anonimizar")
        return anonimizar(texto, DICCIONARIO, REGLAS)

    def _es(self, version_id: int, conjunto: tuple[str, str]) -> bool:
        self.llamadas.append("es_del_conjunto")
        assert conjunto == CONJUNTO_DISCURSO
        return self.es_discurso

    def _existente(self, version_id: int, regla: str) -> ResultadoCargaExterna | None:
        self.llamadas.append("carga_existente")
        return self.carga_previa

    def _leer(self, version_id: int) -> PaqueteLeido:
        self.llamadas.append("leer_paquete")
        if isinstance(self.paquete, Exception):
            raise self.paquete
        return self.paquete

    def _sembrar(self, actores: list[ActorNuevo]) -> ResultadoSiembra:
        self.llamadas.append("sembrar")
        self.sembrados.extend(actores)
        for a in actores:
            if a.clave not in self.catalogo:
                self.catalogo[a.clave] = ActorDelCatalogo(
                    100 + len(self.catalogo), a.clave, a.nombre, a.tipo, a.activo
                )
        return ResultadoSiembra(tuple(a.clave for a in actores), ())

    def _registrar(
        self,
        version_id: int,
        regla: str,
        *,
        filas_leidas: int,
        filas_cargadas: int,
        incidencias: list[IncidenciaExterna],
    ) -> ResultadoCargaExterna:
        self.llamadas.append("registrar_carga")
        self.cargas.append(
            {
                "version": version_id,
                "regla": regla,
                "leidas": filas_leidas,
                "cargadas": filas_cargadas,
                "incidencias": incidencias,
            }
        )
        detenidas = len(
            {(i.miembro, i.fila) for i in incidencias if i.accion == "detener" and i.alcance != "archivo"}
        )
        archivo = any(i.accion == "detener" and i.alcance == "archivo" for i in incidencias)
        estado = "detenida" if archivo else ("parcial" if detenidas else "completa")
        return ResultadoCargaExterna(11, estado, filas_leidas, 0 if archivo else filas_cargadas, detenidas)

    # ---- repositorio
    def guardar(
        self,
        resultado: Any,
        version_id: int,
        actores: Mapping[str, int],
        textos: Mapping[str, Any],
        alcance: Any,
    ) -> dict[str, Any]:
        self.llamadas.append("guardar")
        self.guardado = {
            "resultado": resultado,
            "version": version_id,
            "actores": dict(actores),
            "textos": dict(textos),
            "alcance": alcance,
        }
        return {}


@contextmanager
def _sin_transaccion() -> Any:
    yield


def _importar(f: Falsos) -> Any:
    return importar_discurso(7, entidades=("32",), piezas=f.piezas(), transaccion=_sin_transaccion)


def test_una_version_de_otro_conjunto_no_se_toca() -> None:
    f = Falsos(es_discurso=False)
    assert _importar(f) is None
    assert f.llamadas == ["es_del_conjunto"]


def test_una_version_ya_importada_con_estas_reglas_no_se_repite() -> None:
    f = Falsos()
    f.carga_previa = ResultadoCargaExterna(9, "completa", 2, 2, 0)
    r = _importar(f)
    assert (r.estado, r.carga_id, r.repetida) == ("completa", 9, True)
    assert f.llamadas == ["es_del_conjunto", "carga_existente"]
    assert f.eventos == []


def test_el_flujo_siembra_actores_valida_guarda_registra_y_publica_en_ese_orden() -> None:
    f = Falsos()
    r = _importar(f)
    assert f.llamadas == [
        "es_del_conjunto",
        "carga_existente",
        "leer_paquete",
        "sembrar",
        "anonimizar",
        "guardar",
        "registrar_carga",
    ]
    assert (r.estado, r.filas_leidas, r.filas_cargadas, r.filas_detenidas, r.repetida) == (
        "completa",
        2,
        2,
        0,
        False,
    )
    assert f.cargas[0]["version"] == 7 and f.cargas[0]["regla"] == VERSION_REGLAS
    (evento,) = f.eventos
    assert evento.nombre == EVENTO_DOCUMENTOS_IMPORTADOS
    assert evento.carga == {"version_id": 7, "carga_id": 11, "estado": "completa"}
    assert evento.clave_idempotencia == f"discurso:7:{VERSION_REGLAS}"


def test_el_texto_del_paquete_se_anonimiza_antes_de_guardarse() -> None:
    """DT-53: el nombre de alguien del público no llega a plata; el aviso no dice el nombre."""
    texto = "[titular] Un titular\n[§1] La vecina Rosalba Quiñones dijo que Actor A no ha venido.\n"
    f = Falsos(_paquete(textos={"textos/d-1.txt": texto}))
    r = _importar(f)
    (fragmentos,) = f.guardado["resultado"].fragmentos.values()
    parrafo = next(x for x in fragmentos if x.localizador == "§1")
    assert "Rosalba" not in parrafo.texto and "Quiñones" not in parrafo.texto
    assert parrafo.texto == f"La vecina {MARCA} dijo que Actor A no ha venido."
    (aviso,) = [i for i in f.cargas[0]["incidencias"] if i.miembro == "textos/"]
    assert aviso.accion == "avisar" and "1 personas del público" in aviso.detalle
    assert "Rosalba" not in aviso.detalle
    assert r.estado == "completa"


def test_un_texto_sin_personas_no_genera_aviso() -> None:
    f = Falsos()
    _importar(f)
    assert not [i for i in f.cargas[0]["incidencias"] if i.miembro == "textos/"]


def test_los_actores_del_paquete_se_siembran_con_su_tipo_patrones_y_si_estan_activos() -> None:
    f = Falsos()
    _importar(f)
    por_clave = {a.clave: a for a in f.sembrados}
    assert set(por_clave) == {"actor_a", "actor_b", "partido_x"}
    a = por_clave["actor_a"]
    assert (a.tipo, a.patrones, a.activo) == ("contendiente", ("actor a", "\\ba\\b"), True)
    assert a.notas == "Partido según el prototipo: Partido X"
    assert por_clave["actor_b"].activo is False and por_clave["actor_b"].notas == ""  # rol «inactivo»
    assert (por_clave["partido_x"].tipo, por_clave["partido_x"].activo) == ("partido_coalicion", True)


def test_el_repositorio_recibe_los_ids_de_los_actores_los_textos_y_la_version() -> None:
    f = Falsos()
    _importar(f)
    assert f.guardado["version"] == 7 and f.guardado["actores"] == {
        "actor_a": 1,
        "actor_b": 2,
        "partido_x": 3,
    }
    assert f.guardado["textos"]["d-1"].miembro == "textos/d-1.txt"
    assert f.guardado["textos"]["d-1"].sha256 == "h" * 64
    assert [d["doc_id"] for d in f.guardado["resultado"].documentos] == ["d-1"]


def test_las_incidencias_conservan_accion_registro_y_miembro() -> None:
    af_malo = {**AF, "afirmacion_id": "l-002", "tipo": "ataque", "blanco": ""}
    f = Falsos(_paquete(tablas={"tablas/afirmaciones.csv": [AF, af_malo]}))
    r = _importar(f)
    assert (r.estado, r.filas_leidas, r.filas_cargadas, r.filas_detenidas) == ("parcial", 3, 2, 1)
    detenidas = [i for i in f.cargas[0]["incidencias"] if i.accion == "detener"]
    assert len(detenidas) == 1
    assert (detenidas[0].miembro, detenidas[0].fila, detenidas[0].columna) == (
        "tablas/afirmaciones.csv",
        3,
        "blanco",
    )
    assert detenidas[0].registro["afirmacion_id"] == "l-002"
    # y el evento sigue su camino: lo cargado se usa aunque algo haya quedado en cuarentena
    assert f.eventos[0].carga["estado"] == "parcial"


def test_un_paquete_que_no_se_puede_leer_detiene_la_carga_sin_escribir_nada() -> None:
    f = Falsos(PaqueteInvalido("El paquete no es un ZIP válido"))
    r = _importar(f)
    assert r.estado == "detenida"
    assert "guardar" not in f.llamadas and f.eventos == []
    (i,) = f.cargas[0]["incidencias"]
    assert (i.regla, i.accion, i.alcance) == (
        "formato_no_admitido",
        "detener",
        "archivo",
    ) and "ZIP" in i.detalle


def test_si_falta_una_tabla_obligatoria_se_detiene_el_archivo() -> None:
    p = _paquete()
    tablas = {k: v for k, v in p.tablas.items() if k != "tablas/documentos.csv"}
    f = Falsos(PaqueteLeido(7, tablas, p.textos, p.huellas))
    r = _importar(f)
    assert r.estado == "detenida" and "guardar" not in f.llamadas
    assert any(
        i.regla == "columna_faltante" and "documentos" in i.detalle for i in f.cargas[0]["incidencias"]
    )


def test_si_a_una_tabla_le_falta_una_columna_obligatoria_se_detiene_el_archivo() -> None:
    sin_fecha = {k: v for k, v in DOC.items() if k != "fecha"}
    f = Falsos(_paquete(tablas={"tablas/documentos.csv": [sin_fecha]}))
    r = _importar(f)
    assert r.estado == "detenida" and "guardar" not in f.llamadas
    assert any(i.columna == "fecha" for i in f.cargas[0]["incidencias"])


def test_un_actor_invalido_en_el_catalogo_del_paquete_detiene_el_archivo() -> None:
    malo = [{**ACTORES_CSV[0], "actor": "Clave Mala"}]
    f = Falsos(_paquete(tablas={"catalogos/actores.csv": malo}))

    def sembrar_falla(actores: list[ActorNuevo]) -> ResultadoSiembra:
        raise ActorNoValido("La clave 'Clave Mala' no vale")

    piezas = f.piezas()
    piezas = Piezas(**{**piezas.__dict__, "sembrar": sembrar_falla})
    r = importar_discurso(7, entidades=("32",), piezas=piezas, transaccion=_sin_transaccion)
    assert r is not None and r.estado == "detenida" and "guardar" not in f.llamadas
    assert f.cargas[0]["incidencias"][0].miembro == "catalogos/actores.csv"


@pytest.mark.parametrize("tipo", ["referente", "opcion"])
def test_las_opciones_de_encuesta_se_siembran_con_su_tipo(tipo: str) -> None:
    f = Falsos(
        _paquete(tablas={"catalogos/opciones_encuesta.csv": [{"clave": "x", "nombre": "X", "tipo": tipo}]})
    )
    _importar(f)
    assert {a.clave: a.tipo for a in f.sembrados}["x"] == tipo


ENCUESTA = {
    "encuesta_id": "enc_a",
    "casa": "Casa A",
    "cliente": "",
    "levantamiento_inicio": "",
    "levantamiento_fin": "",
    "muestra": "",
    "metodo": "",
    "margen_error": "",
    "registrada_ieez": "por_verificar",
    "metodologia_publica": "no",
    "fuente_primaria_url": "",
    "fuente_medio_url": "https://a.mx/1",
    "notas": "",
}
RESULTADO = {
    "resultado_id": "res_1",
    "encuesta_id": "enc_a",
    "escenario": "base",
    "actor_o_partido": "otro_x",
    "metrica": "intencion_bruta",
    "valor": "10",
    "nota": "",
}


def test_un_actor_de_un_resultado_que_no_esta_en_el_catalogo_se_siembra_por_clasificar_y_se_avisa() -> None:
    f = Falsos(
        _paquete(tablas={"tablas/encuestas.csv": [ENCUESTA], "tablas/encuestas_resultados.csv": [RESULTADO]})
    )
    r = _importar(f)
    assert r is not None and r.estado == "completa"
    nuevo = next(a for a in f.sembrados if a.clave == "otro_x")
    assert (nuevo.nombre, nuevo.tipo, nuevo.activo) == (
        "otro_x",
        "opcion",
        True,
    ) and "Por clasificar" in nuevo.notas
    assert [x["actor"] for x in f.guardado["resultado"].resultados] == ["otro_x"]
    avisos = [i for i in f.cargas[0]["incidencias"] if i.accion == "avisar" and "por clasificar" in i.detalle]
    assert len(avisos) == 1 and "otro_x" not in avisos[0].detalle  # solo se cuenta


def test_una_clave_de_resultado_que_no_vale_como_actor_deja_sus_resultados_en_cuarentena() -> None:
    mala = {**RESULTADO, "actor_o_partido": "Clave Mala"}
    f = Falsos(
        _paquete(tablas={"tablas/encuestas.csv": [ENCUESTA], "tablas/encuestas_resultados.csv": [mala]})
    )

    def sembrar(actores: list[ActorNuevo]) -> ResultadoSiembra:
        if any(a.clave == "Clave Mala" for a in actores):
            raise ActorNoValido("clave no válida")
        return f._sembrar(actores)

    piezas = Piezas(**{**f.piezas().__dict__, "sembrar": sembrar})
    r = importar_discurso(7, entidades=("32",), piezas=piezas, transaccion=_sin_transaccion)
    assert r is not None and r.estado == "parcial" and f.guardado["resultado"].resultados == []


# --- contrato 1.3: manifiesto, percepción y citas anonimizadas

PERCEPCION_CSV = {
    "percepcion_id": "l-p001",
    "lote_id": "l",
    "doc_id": "d-1",
    "localizador": "§1",
    "municipio": "",
    "sobre": "actor_a",
    "tono": "desfavorable",
    "quien": "ciudadania",
    "tema": "tema_a",
    "asunto": "no ha venido",
    "fragmento": "La vecina Rosalba Quiñones dijo que Actor A no ha venido",
    "notas": "lo dijo la vecina Rosalba Quiñones",
}
TEXTO_CON_PERSONA = "[titular] Un titular\n[§1] La vecina Rosalba Quiñones dijo que Actor A no ha venido.\n"


@pytest.mark.parametrize(
    "manifiesto", ["{}", '{"contrato": "1.1"}', '{"contrato": "1.2"}', '{"contrato": "1.3"}']
)
def test_se_admiten_los_contratos_1_1_a_1_3(manifiesto: str) -> None:
    f = Falsos(_paquete(textos={"manifiesto.json": manifiesto}))
    assert _importar(f).estado == "completa"


def test_un_contrato_que_no_se_conoce_detiene_el_archivo() -> None:
    f = Falsos(_paquete(textos={"manifiesto.json": '{"contrato": "2.0"}'}))
    r = _importar(f)
    assert r.estado == "detenida" and "guardar" not in f.llamadas
    (i,) = f.cargas[0]["incidencias"]
    assert i.regla == "formato_no_admitido" and "2.0" in i.detalle


def test_la_cita_y_las_notas_de_la_percepcion_se_anonimizan() -> None:
    f = Falsos(
        _paquete(
            tablas={"tablas/percepcion.csv": [PERCEPCION_CSV]},
            textos={"textos/d-1.txt": TEXTO_CON_PERSONA},
        )
    )
    r = _importar(f)
    (p,) = f.guardado["resultado"].percepcion
    assert "Rosalba" not in p["cita"] and MARCA in p["cita"] and p["cita_coincide"] is True
    assert "Rosalba" not in p["notas"]
    assert r.estado == "completa" and r.filas_cargadas == 3


def test_la_cita_de_la_demanda_se_anonimiza() -> None:
    senal = {
        "senal_id": "l-d001",
        "doc_id": "d-1",
        "localizador": "§1",
        "municipio": "32010",
        "tema": "tema_a",
        "asunto": "no ha venido",
        "tipo": "queja",
        "formulada_por": "ciudadania",
        "fragmento": "La vecina Rosalba Quiñones dijo que Actor A no ha venido",
        "notas": "",
    }
    f = Falsos(_paquete(tablas={"tablas/demanda.csv": [senal]}, textos={"textos/d-1.txt": TEXTO_CON_PERSONA}))
    _importar(f)
    (s,) = f.guardado["resultado"].demanda
    assert "Rosalba" not in s["cita"] and MARCA in s["cita"]


def test_si_a_la_percepcion_le_falta_una_columna_se_detiene_el_archivo() -> None:
    sin_tono = {k: v for k, v in PERCEPCION_CSV.items() if k != "tono"}
    f = Falsos(_paquete(tablas={"tablas/percepcion.csv": [sin_tono]}))
    assert _importar(f).estado == "detenida"
    assert any(i.columna == "tono" for i in f.cargas[0]["incidencias"])


def test_las_reglas_suben_de_version_con_el_retiro_por_alcance() -> None:
    assert VERSION_REGLAS == "discurso-2026.12.4"


# --- alcance del paquete (4 dic 2026)


def test_el_repositorio_recibe_el_alcance_con_los_documentos_que_trae_y_la_lista_retirar() -> None:
    manifiesto = '{"retirar": {"documentos": ["d-9"], "propuestas": ["prop-1"]}}'
    f = Falsos(_paquete(textos={"manifiesto.json": manifiesto}))
    assert _importar(f).estado == "completa"
    alcance = f.guardado["alcance"]
    assert alcance.documentos == {"d-1"}
    assert alcance.retirados("documentos") == {"d-9"} and alcance.retirados("propuestas") == {"prop-1"}
    assert alcance.documentos_en_alcance() == {"d-1", "d-9"}


def test_un_retirar_mal_formado_detiene_el_archivo_sin_escribir() -> None:
    f = Falsos(_paquete(textos={"manifiesto.json": '{"retirar": {"afirmaciones": ["x"]}}'}))
    r = _importar(f)
    assert r.estado == "detenida" and "guardar" not in f.llamadas
    (i,) = f.cargas[0]["incidencias"]
    assert (i.regla, i.miembro) == ("formato_no_admitido", "manifiesto.json") and "afirmaciones" in i.detalle


def test_pedir_retirar_un_documento_que_el_paquete_trae_lo_conserva_y_avisa() -> None:
    f = Falsos(_paquete(textos={"manifiesto.json": '{"retirar": {"documentos": ["d-1"]}}'}))
    r = _importar(f)
    assert r.estado == "completa" and f.guardado["alcance"].retirados("documentos") == frozenset()
    (aviso,) = [i for i in f.cargas[0]["incidencias"] if i.miembro == "manifiesto.json"]
    assert (aviso.accion, aviso.regla) == ("avisar", "registro_duplicado")
    assert "documentos d-1" in aviso.detalle
