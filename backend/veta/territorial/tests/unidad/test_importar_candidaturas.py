"""Unidad: importación de candidaturas desde un CSV (E3, commit 9). Solo quien encabeza (R4); todo o nada:
si una fila tiene un error, no se importa ninguna."""

import io

from veta.territorial.aplicacion.importar_candidaturas import (
    CandidaturaParaGuardar,
    ContextoCandidaturas,
    importar_candidaturas,
    leer_csv,
)

ENCABEZADO = (
    "cargo,anio,demarcacion_nivel,demarcacion_clave,partidos,opcion_columna,nombre_candidatura,actor_clave\n"
)


def _contexto() -> ContextoCandidaturas:
    return ContextoCandidaturas(
        elecciones={("gubernatura", 2021): 1, ("ayuntamiento", 2024): 2},
        partidos={1: {"pan", "pri", "prd", "morena", "pt"}, 2: {"pan", "pri", "morena"}},
        independientes={1: set(), 2: {"CAND_IND_1"}},
        municipios={"32010", "32056"},
        distritos=18,
        actores={"lalo", "marisa_ortega"},
    )


class RepoFalso:
    def __init__(self) -> None:
        self.guardadas: list[CandidaturaParaGuardar] = []

    def contexto_candidaturas(self) -> ContextoCandidaturas:
        return _contexto()

    def guardar_candidaturas(self, filas: list[CandidaturaParaGuardar], fuente: str) -> int:
        self.guardadas = filas
        return len(filas)


def _csv(*filas: str) -> io.StringIO:
    return io.StringIO(ENCABEZADO + "".join(f + "\n" for f in filas))


def test_importa_filas_validas() -> None:
    repo = RepoFalso()
    resultado = importar_candidaturas(
        leer_csv(
            _csv(
                "gubernatura,2021,estado,32,pan;pri;prd,,Candidata Uno,",
                "gubernatura,2021,estado,32,morena;pt,,Candidato Dos,",
                "ayuntamiento,2024,municipio,32010,pri,,Candidato Tres,lalo",
                "ayuntamiento,2024,municipio,32056,,CAND_IND_1,Candidata Independiente,",
            )
        ),
        fuente="candidaturas.csv",
        repo=repo,
    )
    assert (resultado.errores, resultado.guardadas) == ([], 4)
    assert repo.guardadas[0] == CandidaturaParaGuardar(
        1, "estado", "32", ("pan", "pri", "prd"), None, "Candidata Uno", None
    )
    assert repo.guardadas[2].actor_clave == "lalo"
    assert repo.guardadas[3].opcion_columna == "CAND_IND_1"


def test_una_fila_con_error_detiene_todo() -> None:
    repo = RepoFalso()
    resultado = importar_candidaturas(
        leer_csv(
            _csv(
                "gubernatura,2021,estado,32,pan,,Uno,",
                "senaduria,2021,estado,32,pan,,Dos,",  # elección inexistente
                "gubernatura,2021,municipio,32010,pan,,Tres,",  # nivel que no es del cargo
                "ayuntamiento,2024,municipio,32999,pan,,Cuatro,",  # municipio inexistente
                "ayuntamiento,2024,municipio,32010,mc,,Cinco,",  # partido que no está en la boleta
                "ayuntamiento,2024,municipio,32010,,,Seis,",  # sin partido ni columna
                "ayuntamiento,2024,municipio,32010,pan,,,",  # sin nombre
                "ayuntamiento,2024,municipio,32010,pan,,Ocho,pacho",  # actor fuera del catálogo
            )
        ),
        fuente="c.csv",
        repo=repo,
    )
    assert resultado.guardadas == 0
    assert repo.guardadas == []
    assert [e.fila for e in resultado.errores] == [3, 4, 5, 6, 7, 8, 9]
    assert "senaduria" in resultado.errores[0].detalle


def test_encabezado_incompleto() -> None:
    resultado = importar_candidaturas(
        leer_csv(io.StringIO("cargo,anio\ngubernatura,2021\n")), fuente="c.csv", repo=RepoFalso()
    )
    assert resultado.errores[0].fila == 1
    assert "columnas" in resultado.errores[0].detalle


def test_distrito_fuera_de_rango() -> None:
    contexto = _contexto()
    contexto.elecciones[("diputacion_local", 2024)] = 3
    contexto.partidos[3] = {"pan"}
    contexto.independientes[3] = set()

    class Repo(RepoFalso):
        def contexto_candidaturas(self) -> ContextoCandidaturas:
            return contexto

    resultado = importar_candidaturas(
        leer_csv(
            _csv(
                "diputacion_local,2024,distrito_local,19,pan,,Uno,",
                "diputacion_local,2024,distrito_local,3,pan,,Dos,",
            )
        ),
        fuente="c.csv",
        repo=Repo(),
    )
    assert [e.fila for e in resultado.errores] == [2]
