"""Integración (PostGIS real y disco temporal): el paquete de discurso entra a oro, de punta a punta.

Datos sintéticos (nada de personas ni medios reales). Se crea la versión de bronce directamente, sin
pasar por los adaptadores de ingesta (un módulo no importa los de otro), y se corre el suscriptor real
de `entorno`.

Cubre lo que pide E2: conteos de oro contra el archivo, idempotencia, corrección por id estable con
linaje, retiro sin borrar, cuarentena con su motivo, medio propio marcado (R8), actores que no se
reactivan y paquete mal formado.
"""

import csv
import hashlib
import io
import os
import zipfile
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from django.core.management import call_command

from veta.compartido.eventos import EventoDominio
from veta.entorno.adaptadores.orm.discurso import (
    Afirmacion,
    AfirmacionActorMencionado,
    AfirmacionBlanco,
    AfirmacionMunicipio,
    CifraCitada,
    DiscursoCambio,
    Documento,
    DocumentoTexto,
    Encuesta,
    EncuestaResultado,
    Fragmento,
    Medio,
    Propuesta,
    PropuestaAfirmacion,
    TemaDiscurso,
    Trayectoria,
    TrayectoriaAfirmacion,
)
from veta.entorno.adaptadores.orm.recoleccion import DemandaCiudadana, Percepcion
from veta.entorno.adaptadores.tareas.importacion import al_cargar_version, importar
from veta.entorno.aplicacion.importar_discurso import ResultadoImportacion
from veta.plataforma.aplicacion.eventos import suscriptores

Version = apps.get_model("ingesta", "Version")
Conjunto = apps.get_model("ingesta", "Conjunto")
Carga = apps.get_model("ingesta", "Carga")
Cuarentena = apps.get_model("ingesta", "Cuarentena")
Validacion = apps.get_model("ingesta", "Validacion")
Actor = apps.get_model("plataforma", "Actor")
OutboxOrm = apps.get_model("plataforma", "OutboxOrm")
AvisoOrm = apps.get_model("plataforma", "AvisoOrm")

pytestmark = pytest.mark.django_db(transaction=True)

ACTORES = [
    {
        "actor": "actor_a",
        "nombre": "Actor A",
        "rol": "aspirante",
        "partido": "Partido X",
        "patrones": "actor a",
        "tipo": "contendiente",
    },
    {
        "actor": "actor_b",
        "nombre": "Actor B",
        "rol": "rival",
        "partido": "Partido Y",
        "patrones": "actor b",
        "tipo": "contendiente",
    },
]
OPCIONES = [
    {"clave": "partido_x", "nombre": "Partido X", "tipo": "partido_coalicion"},
    {"clave": "no_sabe", "nombre": "No sabe", "tipo": "opcion"},
]
TEXTO_D1 = "[titular] Titular uno\n[§1] El agua es un derecho y hay que cuidarla.\n[§2] Segundo párrafo.\n"
TEXTO_D2 = "[titular] Titular dos\n[00:00:10] Hablamos del campo y de las presas.\n"


def importar_ok(version_id: int) -> ResultadoImportacion:
    r = importar(version_id)
    assert r is not None
    return r


def _csv(filas: list[dict[str, str]], columnas: list[str] | None = None) -> str:
    columnas = columnas or (list(filas[0]) if filas else ["x"])
    salida = io.StringIO()
    w = csv.DictWriter(salida, fieldnames=columnas, lineterminator="\n")
    w.writeheader()
    w.writerows(filas)
    return salida.getvalue()


def _doc(i: int, **cambios: str) -> dict[str, str]:
    return {
        "doc_id": f"d-{i}",
        "tipo": "prensa",
        "medio": "Medio A",
        "medio_propio": "no",
        "formato": "nota",
        "fecha": f"2026-10-0{i}",
        "titulo": f"Titular {'uno' if i == 1 else 'dos'}",
        "url": f"https://a.mx/{i}",
        "actor_principal": "actor_a",
        "notas": "",
        **cambios,
    }


def _af(n: int, doc: str = "d-1", **cambios: str) -> dict[str, str]:
    return {
        "afirmacion_id": f"lote_001-00{n}",
        "lote_id": "lote_001",
        "doc_id": doc,
        "actor": "actor_a",
        "localizador": "§1",
        "forma": "parafrasis",
        "hablante_confianza": "na",
        "tema": "agua",
        "subtema": "",
        "afirmacion": f"Dice algo {n}",
        "tipo": "vision",
        "concrecion": "idea_general",
        "municipios": "",
        "municipios_clave": "32010",
        "actores_mencionados": "",
        "blanco": "",
        "datos_citados": "",
        "notas": "",
        "revisado": "por_verificar_fuente",
        **cambios,
    }


PROPUESTA = {
    "propuesta_id": "prop-a-01",
    "actor_id": "actor_a",
    "tema": "agua",
    "ambito": "x",
    "descripcion_corta": "Cuidar el agua",
    "concrecion": "propuesta",
    "primera_mencion": "2026-10-01",
    "ultima_mencion": "2026-10-01",
    "num_menciones": "1",
    "afirmaciones": "lote_001-001",
    "municipios_clave": "32010;32056",
    "notas": "",
}
CIFRA = {
    "cifra_id": "cif-001",
    "afirmacion_id": "lote_001-001",
    "actor_id": "actor_a",
    "fecha": "2026-10-01",
    "indicador": "presas",
    "valor": "10-12",
    "unidad": "presas",
    "periodo_referido": "",
    "fuente_que_cita": "",
    "fuente_oficial_comparable": "",
    "valor_oficial": "",
    "estado": "por_verificar",
    "notas": "",
}
REGISTRO = {
    "registro_id": "t-1",
    "actor_id": "actor_a",
    "fecha": "2013-03-12",
    "tipo": "iniciativa",
    "descripcion": "Iniciativa",
    "autoria": "propia",
    "resultado": "Aprobada",
    "fuente_oficial_url": "https://gaceta.example/1",
    "notas": "afirmaciones: lote_001-001",
}


ENCUESTA = {
    "encuesta_id": "enc_a_oct26",
    "casa": "Casa A",
    "cliente": "Medio A",
    "levantamiento_inicio": "2026-10-01",
    "levantamiento_fin": "2026-10-03",
    "muestra": "1000",
    "metodo": "vivienda",
    "margen_error": "3.1",
    "registrada_ieez": "por_verificar",
    "metodologia_publica": "si",
    "fuente_primaria_url": "",
    "fuente_medio_url": "https://a.mx/1",
    "notas": "",
}
RESULTADOS = [
    {
        "resultado_id": "res_001",
        "encuesta_id": "enc_a_oct26",
        "escenario": "base",
        "actor_o_partido": "actor_a",
        "metrica": "intencion_bruta",
        "valor": "33.1",
        "nota": "",
    },
    {
        "resultado_id": "res_002",
        "encuesta_id": "enc_a_oct26",
        "escenario": "base",
        "actor_o_partido": "partido_x",
        "metrica": "preferencia_partido",
        "valor": "26.1",
        "nota": "",
    },
    {
        "resultado_id": "res_003",
        "encuesta_id": "enc_a_oct26",
        "escenario": "base",
        "actor_o_partido": "no_sabe",
        "metrica": "intencion_bruta",
        "valor": "12",
        "nota": "",
    },
]


def _miembros(**tablas: Any) -> dict[str, str]:
    """El paquete mínimo válido; `tablas` reemplaza tablas por nombre corto (filas) y `textos` los textos."""
    base: dict[str, Any] = {
        "documentos": [_doc(1), _doc(2)],
        "afirmaciones": [_af(1), _af(2, "d-2", localizador="00:00:10")],
        "propuestas": [PROPUESTA],
        "cifras_citadas": [CIFRA],
        "trayectoria": [REGISTRO],
        "encuestas": [ENCUESTA],
        "encuestas_resultados": RESULTADOS,
    }
    textos = tablas.pop("textos", {"d-1": TEXTO_D1, "d-2": TEXTO_D2})
    base.update(tablas)
    m: dict[str, str] = {}
    cols = {
        "documentos": list(_doc(1)),
        "afirmaciones": list(_af(1)),
        "propuestas": list(PROPUESTA),
        "cifras_citadas": list(CIFRA),
        "trayectoria": list(REGISTRO),
        "encuestas": list(ENCUESTA),
        "encuestas_resultados": list(RESULTADOS[0]),
        "demanda": [
            "senal_id",
            "doc_id",
            "localizador",
            "municipio",
            "tema",
            "asunto",
            "tipo",
            "formulada_por",
            "fragmento",
            "notas",
        ],
        "percepcion": [
            "percepcion_id",
            "lote_id",
            "doc_id",
            "localizador",
            "municipio",
            "sobre",
            "tono",
            "quien",
            "tema",
            "asunto",
            "fragmento",
            "notas",
        ],
    }
    for nombre, filas in base.items():
        m[f"tablas/{nombre}.csv"] = _csv(filas, cols[nombre])
    m["catalogos/actores.csv"] = _csv(ACTORES)
    m["catalogos/opciones_encuesta.csv"] = _csv(OPCIONES)
    m["catalogos/temas.csv"] = _csv(
        [{"tema": "agua", "descripcion": "Agua"}, {"tema": "campo", "descripcion": "Campo"}]
    )
    m["catalogos/temas_ambitos.csv"] = _csv(
        [
            {"tema": "agua", "ambito_num": "5", "ambito": "Agua y medio ambiente"},
            {"tema": "campo", "ambito_num": "7", "ambito": "Campo"},
        ]
    )
    m["catalogos/blancos.csv"] = _csv(
        [{"blanco": "gobierno_estatal", "tipo": "gobierno", "descripcion": "Gobierno"}]
    )
    m["catalogos/medios.csv"] = _csv(
        [{"medio": "Medio A", "dominio": "a.mx", "medio_propio": "no", "metodo": "wp_api", "notas": ""}]
    )
    for doc_id, texto in textos.items():
        m[f"textos/{doc_id}.txt"] = texto
    m["manifiesto.json"] = "{}"
    return m


@pytest.fixture
def conjunto(catalogos: None, settings: Any, tmp_path: Path) -> Any:
    settings.VETA_BRONCE_DIR = tmp_path / "bronce"
    call_command("cargar_fuentes")
    return Conjunto.objects.get(fuente__clave="F-40", nombre="Contrato de discurso 1.1")


def _version(conjunto: Any, settings: Any, miembros: dict[str, str], obtenido_por: str = "sistema") -> int:
    """Deja el ZIP en bronce y su versión registrada, como lo haría M-08."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, contenido in miembros.items():
            z.writestr(nombre, contenido)
    datos = buffer.getvalue()
    sha = hashlib.sha256(datos).hexdigest()
    ruta = Path(settings.VETA_BRONCE_DIR) / f"{sha}.zip"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(datos)
    return int(
        Version.objects.create(
            conjunto=conjunto,
            sha256=sha,
            ruta=ruta.name,
            nombre_original="p.zip",
            bytes=len(datos),
            fecha_obtencion="2026-11-04T00:00:00Z",
            mecanismo_usado_id="M-08",
            obtenido_por=obtenido_por,
            estado_id="recibida",
            ficha={},
        ).pk
    )


def _importar(conjunto: Any, settings: Any, **tablas: Any) -> tuple[int, ResultadoImportacion]:
    v = _version(conjunto, settings, _miembros(**tablas))
    return v, importar_ok(v)


# --- el suscriptor


def test_el_suscriptor_de_entorno_escucha_las_versiones_cargadas() -> None:
    nombres = [n for n, _ in suscriptores.suscriptores("fuente.version_cargada")]
    assert "entorno.importar_discurso" in nombres


def test_una_version_de_otro_conjunto_se_ignora(conjunto: Any, settings: Any) -> None:
    otro = Conjunto.objects.exclude(pk=conjunto.pk).first()
    v = _version(otro, settings, {"x.csv": "a\n1\n"})
    assert importar(v) is None
    assert Documento.objects.count() == 0 and Carga.objects.count() == 0


# --- importación completa


def test_la_importacion_completa_deja_en_oro_lo_que_trae_el_archivo(conjunto: Any, settings: Any) -> None:
    v, r = _importar(conjunto, settings)
    assert (r.estado, r.filas_leidas, r.filas_cargadas, r.filas_detenidas) == ("completa", 11, 11, 0)
    assert Version.objects.get(pk=v).estado_id == "procesada"
    # conteos contra el archivo (no cifras escritas a mano)
    miembros = _miembros()
    esperados: dict[Any, str] = {
        Documento: "documentos",
        Afirmacion: "afirmaciones",
        Propuesta: "propuestas",
        CifraCitada: "cifras_citadas",
        Trayectoria: "trayectoria",
        Encuesta: "encuestas",
        EncuestaResultado: "encuestas_resultados",
    }
    for modelo, nombre in esperados.items():
        filas = list(csv.DictReader(io.StringIO(miembros[f"tablas/{nombre}.csv"])))
        assert modelo.objects.filter(vigente=True).count() == len(filas), nombre
    assert Actor.objects.filter(clave__in=["actor_a", "actor_b", "partido_x"]).count() == 3
    assert {t.clave: t.ambito for t in TemaDiscurso.objects.all()} == {
        "agua": "Agua y medio ambiente",
        "campo": "Campo",
    }


def test_las_afirmaciones_quedan_ligadas_a_su_fragmento_exacto_y_marcadas_como_importadas(
    conjunto: Any, settings: Any
) -> None:
    _importar(conjunto, settings)
    a1 = Afirmacion.objects.select_related("fragmento").get(afirmacion_id="lote_001-001")
    assert (a1.localizador, a1.fragmento.localizador, a1.fragmento.texto) == (
        "§1",
        "§1",
        "El agua es un derecho y hay que cuidarla.",
    )
    a2 = Afirmacion.objects.select_related("fragmento").get(afirmacion_id="lote_001-002")
    assert a2.fragmento.localizador == "00:00:10"
    assert a1.origen_registro_id == "importado" and a1.capturado_por is None
    assert a1.version_id == a1.primera_version_id


def test_el_texto_numerado_queda_en_plata_con_su_huella_y_conteo_de_palabras(
    conjunto: Any, settings: Any
) -> None:
    _importar(conjunto, settings)
    dt = DocumentoTexto.objects.get(documento__doc_id="d-1")
    assert dt.miembro == "textos/d-1.txt" and len(dt.sha256 or "") == 64
    assert list(dt.fragmentos.values_list("localizador", flat=True)) == ["titular", "§1", "§2"]
    assert dt.palabras == 2 + 9 + 2


def test_municipios_menciones_y_blancos_quedan_en_sus_puentes(conjunto: Any, settings: Any) -> None:
    ataque = _af(
        3,
        tipo="ataque",
        blanco="gobierno_estatal",
        actores_mencionados="Actor B;Una Persona Fuera",
        municipios_clave="32010;14025",
    )
    _importar(conjunto, settings, afirmaciones=[_af(1), ataque])
    assert set(
        AfirmacionMunicipio.objects.filter(afirmacion__afirmacion_id="lote_001-003").values_list(
            "cvegeo", flat=True
        )
    ) == {"32010", "14025"}
    assert list(AfirmacionBlanco.objects.values_list("blanco__clave", flat=True)) == ["gobierno_estatal"]
    assert list(AfirmacionActorMencionado.objects.values_list("actor__clave", flat=True)) == ["actor_b"]
    assert "Persona" not in str(
        list(AfirmacionActorMencionado.objects.values())
    )  # R4, R5: el nombre no se guarda


def test_propuestas_cifras_y_trayectoria_con_sus_relaciones(conjunto: Any, settings: Any) -> None:
    _importar(conjunto, settings)
    assert list(PropuestaAfirmacion.objects.values_list("afirmacion__afirmacion_id", flat=True)) == [
        "lote_001-001"
    ]
    assert sorted(Propuesta.objects.get().municipios.values_list("cvegeo", flat=True)) == ["32010", "32056"]
    cifra = CifraCitada.objects.get()
    assert (str(cifra.valor), str(cifra.valor_maximo)) == ("10.000000", "12.000000")
    assert list(TrayectoriaAfirmacion.objects.values_list("afirmacion__afirmacion_id", flat=True)) == [
        "lote_001-001"
    ]
    assert Trayectoria.objects.get().sentido_voto_id is None


def test_el_contrato_1_4_trae_candidaturas_precision_de_fecha_y_tema_de_la_fuente(
    conjunto: Any, settings: Any
) -> None:
    import csv as _csv
    import io as _io

    candidatura = {**REGISTRO, "registro_id": "t-2", "tipo": "candidatura", "autoria": "", "notas": "",
                   "fecha": "2016-01-01", "fecha_precision": "anio", "tema_fuente": "Electoral"}  # fmt: skip
    con_tema = {**REGISTRO, "fecha_precision": "", "tema_fuente": "Salud;Economía"}
    m = _miembros()
    salida = _io.StringIO()
    escritor = _csv.DictWriter(salida, fieldnames=[*REGISTRO, "fecha_precision", "tema_fuente"])
    escritor.writeheader()
    escritor.writerows([con_tema, candidatura])
    m["tablas/trayectoria.csv"] = salida.getvalue()
    m["manifiesto.json"] = '{"contrato": "1.4"}'
    r = importar_ok(_version(conjunto, settings, m))
    assert r.estado == "completa" and r.filas_detenidas == 0
    filas = {t.registro_id: t for t in Trayectoria.objects.all()}
    assert (filas["t-2"].tipo_id, filas["t-2"].fecha_precision, filas["t-2"].tema_fuente) == (
        "candidatura",
        "anio",
        "Electoral",
    )
    assert (filas["t-1"].fecha_precision, filas["t-1"].tema_fuente) == ("dia", "Salud;Economía")


def test_un_medio_propio_queda_marcado_y_ligado_al_aspirante(conjunto: Any, settings: Any) -> None:
    docs = [_doc(1, medio="Canal Propio", medio_propio="si"), _doc(2)]
    _importar(conjunto, settings, documentos=docs)
    propio = Medio.objects.get(clave="canal_propio")
    assert propio.es_propio is True and propio.propio_de.clave == "actor_a"
    assert Medio.objects.get(clave="medio_a").es_propio is False
    assert Medio.objects.get(clave="medio_a").metodo_id == "wp_api"


# --- encuestas


def test_la_encuesta_queda_ligada_a_la_nota_que_la_difundio_con_sus_datos_tecnicos(
    conjunto: Any, settings: Any
) -> None:
    _importar(conjunto, settings)
    e = Encuesta.objects.select_related("documento", "registrada_ante").get()
    assert (e.casa, e.cliente, e.muestra, str(e.margen_error), e.metodo_id) == (
        "Casa A",
        "Medio A",
        1000,
        "3.10",
        "vivienda",
    )
    assert (e.registrada_ante_id, e.metodologia_publica, e.documento.doc_id) == ("por_verificar", True, "d-1")
    assert (str(e.levantamiento_inicio), str(e.levantamiento_fin)) == ("2026-10-01", "2026-10-03")


def test_los_resultados_valen_para_cualquier_tipo_de_actor(conjunto: Any, settings: Any) -> None:
    _importar(conjunto, settings)
    por_actor = {
        r.actor.clave: (r.actor.tipo_id, str(r.valor))
        for r in EncuestaResultado.objects.select_related("actor")
    }
    assert por_actor == {
        "actor_a": ("contendiente", "33.1000"),
        "partido_x": ("partido_coalicion", "26.1000"),
        "no_sabe": ("opcion", "12.0000"),
    }


def test_un_actor_de_un_resultado_fuera_del_catalogo_se_siembra_por_clasificar(
    conjunto: Any, settings: Any
) -> None:
    nuevo = {**RESULTADOS[0], "resultado_id": "res_009", "actor_o_partido": "otro_z"}
    _, r = _importar(conjunto, settings, encuestas_resultados=[*RESULTADOS, nuevo])
    assert r.estado == "completa" and r.filas_detenidas == 0
    a = Actor.objects.get(clave="otro_z")
    assert (a.tipo_id, a.activo) == ("opcion", True) and "Por clasificar" in a.notas
    assert EncuestaResultado.objects.get(resultado_id="res_009").actor_id == a.pk
    assert Validacion.objects.filter(accion_id="avisar", detalle__contains="por clasificar").count() == 1


def test_una_encuesta_corregida_se_actualiza_y_conserva_el_valor_anterior(
    conjunto: Any, settings: Any
) -> None:
    v1, _ = _importar(conjunto, settings)
    corregida = {**ENCUESTA, "margen_error": "3.5", "registrada_ieez": "si"}
    v2, _ = _importar(conjunto, settings, encuestas=[corregida])
    e = Encuesta.objects.get()
    assert (str(e.margen_error), e.registrada_ante_id, e.version_id, e.primera_version_id) == (
        "3.50",
        "ieez",
        v2,
        v1,
    )
    cambio = DiscursoCambio.objects.get(tabla="encuesta")
    assert cambio.antes == {"margen_error": "3.10", "registrada_ante_id": "por_verificar"}
    assert cambio.despues == {"margen_error": "3.5", "registrada_ante_id": "ieez"}


def test_un_resultado_con_valor_imposible_se_detiene_y_los_demas_pasan(conjunto: Any, settings: Any) -> None:
    mal = {**RESULTADOS[0], "resultado_id": "res_010", "valor": "133"}
    _, r = _importar(conjunto, settings, encuestas_resultados=[*RESULTADOS, mal])
    assert r.estado == "parcial" and EncuestaResultado.objects.count() == 3
    assert "133" in str(Cuarentena.objects.get().registro_original)


# --- la carga y el evento


def test_la_carga_queda_registrada_y_se_publica_el_evento_de_la_cadena(conjunto: Any, settings: Any) -> None:
    v, _ = _importar(conjunto, settings)
    carga = Carga.objects.get(version_id=v)
    assert (carga.estado_id, carga.regla_version, carga.filas_cargadas) == (
        "completa",
        "discurso-2026.12.4",
        11,
    )
    evento = OutboxOrm.objects.get(evento="discurso.documentos_importados")
    assert evento.carga == {"version_id": v, "carga_id": carga.pk, "estado": "completa"}


# --- idempotencia


def test_reimportar_la_misma_version_no_cambia_nada(conjunto: Any, settings: Any) -> None:
    v, primera = _importar(conjunto, settings)
    antes = (
        Documento.objects.count(),
        Afirmacion.objects.count(),
        Fragmento.objects.count(),
        DiscursoCambio.objects.count(),
    )
    segunda = importar_ok(v)
    assert segunda.repetida is True and segunda.carga_id == primera.carga_id
    assert antes == (
        Documento.objects.count(),
        Afirmacion.objects.count(),
        Fragmento.objects.count(),
        DiscursoCambio.objects.count(),
    )
    assert OutboxOrm.objects.filter(evento="discurso.documentos_importados").count() == 1


def test_un_paquete_nuevo_con_los_mismos_datos_no_cambia_ninguna_fila(conjunto: Any, settings: Any) -> None:
    v1, _ = _importar(conjunto, settings)
    miembros = _miembros()
    miembros["manifiesto.json"] = '{"otra": "huella"}'  # otro archivo, mismas tablas
    v2 = _version(conjunto, settings, miembros)
    importar_ok(v2)
    assert DiscursoCambio.objects.count() == 0
    assert (
        Afirmacion.objects.filter(version_id=v1).count() == Afirmacion.objects.count()
    )  # nadie pasó a la versión 2


def test_el_suscriptor_real_importa_desde_el_evento(conjunto: Any, settings: Any) -> None:
    v = _version(conjunto, settings, _miembros())
    al_cargar_version(
        EventoDominio("fuente.version_cargada", {"version_id": v, "conjunto_id": conjunto.pk}, f"version:{v}")
    )
    assert Afirmacion.objects.count() == 2


# --- corrección por id estable, linaje y retiro


def test_una_afirmacion_corregida_se_actualiza_por_su_id_y_conserva_el_linaje(
    conjunto: Any, settings: Any
) -> None:
    v1, _ = _importar(conjunto, settings)
    corregida = _af(1, afirmacion="Dice algo corregido", tema="campo")
    v2, _ = _importar(conjunto, settings, afirmaciones=[corregida, _af(2, "d-2", localizador="00:00:10")])
    a = Afirmacion.objects.get(afirmacion_id="lote_001-001")
    assert (a.texto, a.tema.clave, a.version_id, a.primera_version_id) == (
        "Dice algo corregido",
        "campo",
        v2,
        v1,
    )
    cambio = DiscursoCambio.objects.get(tabla="afirmacion", clave="lote_001-001")
    assert cambio.version_id == v2
    assert cambio.antes["texto"] == "Dice algo 1" and cambio.despues["texto"] == "Dice algo corregido"
    assert Afirmacion.objects.count() == 2  # no se duplicó


def _con_manifiesto(manifiesto: str, **tablas: Any) -> dict[str, str]:
    m = _miembros(**tablas)
    m["manifiesto.json"] = manifiesto
    return m


def test_lo_que_ya_no_viene_de_un_documento_que_el_paquete_trae_queda_no_vigente_sin_borrarse(
    conjunto: Any, settings: Any
) -> None:
    _importar(conjunto, settings)
    # d-1 sigue en el paquete pero ya no trae su cifra: la cifra se retira, sin borrarse.
    _importar(conjunto, settings, cifras_citadas=[])
    assert CifraCitada.objects.get().vigente is False
    assert DiscursoCambio.objects.filter(tabla="cifra_citada").count() == 1


def test_las_propuestas_solo_se_retiran_si_el_manifiesto_las_nombra_y_si_vuelven_se_reactivan(
    conjunto: Any, settings: Any
) -> None:
    _importar(conjunto, settings)
    _importar(conjunto, settings, propuestas=[])  # no viene, pero nadie pidió retirarla
    assert Propuesta.objects.get().vigente is True
    retira = _con_manifiesto('{"retirar": {"propuestas": ["prop-a-01"]}}', propuestas=[])
    importar_ok(_version(conjunto, settings, retira))
    assert Propuesta.objects.get().vigente is False
    assert PropuestaAfirmacion.objects.count() == 1  # el historial sigue ahí
    importar_ok(_version(conjunto, settings, _con_manifiesto('{"n": 3}')))  # vuelve a venir
    assert Propuesta.objects.get().vigente is True
    assert DiscursoCambio.objects.filter(tabla="propuesta").count() == 2  # se retiró y se reactivó


def test_un_paquete_con_unas_cuantas_notas_no_retira_las_demas(conjunto: Any, settings: Any) -> None:
    """El defecto del 4 dic 2026: un paquete con una sola nota retiraba todo lo demás."""
    _importar(conjunto, settings, demanda=[_senal(1)])
    solo_d2 = _con_manifiesto(
        '{"parcial": 1}',
        documentos=[_doc(2)],
        afirmaciones=[_af(2, "d-2", localizador="00:00:10")],
        propuestas=[],
        cifras_citadas=[],
        trayectoria=[],
        encuestas=[],
        encuestas_resultados=[],
        demanda=[],
        textos={"d-2": TEXTO_D2},
    )
    importar_ok(_version(conjunto, settings, solo_d2))
    for modelo in (Documento, Afirmacion, Propuesta, CifraCitada, Trayectoria, Encuesta, EncuestaResultado):
        assert not modelo.objects.filter(vigente=False).exists(), modelo.__name__
    assert DemandaCiudadana.objects.get().vigente  # su nota (d-1) no venía


def test_retirar_un_documento_retira_lo_que_depende_de_el_y_nada_mas(conjunto: Any, settings: Any) -> None:
    _importar(conjunto, settings, demanda=[_senal(1)])
    sin_d1 = _con_manifiesto(
        '{"retirar": {"documentos": ["d-1"]}}',
        documentos=[_doc(2)],
        afirmaciones=[_af(2, "d-2", localizador="00:00:10")],
        propuestas=[],
        cifras_citadas=[],
        trayectoria=[],
        encuestas=[],
        encuestas_resultados=[],
        textos={"d-2": TEXTO_D2},
    )
    importar_ok(_version(conjunto, settings, sin_d1))  # sin tabla de demanda: igual se retira la de d-1
    assert not Documento.objects.get(doc_id="d-1").vigente and Documento.objects.get(doc_id="d-2").vigente
    assert not Afirmacion.objects.get(afirmacion_id="lote_001-001").vigente
    assert Afirmacion.objects.get(afirmacion_id="lote_001-002").vigente
    assert not CifraCitada.objects.get().vigente  # su afirmación es de d-1
    assert not DemandaCiudadana.objects.get().vigente
    assert Propuesta.objects.get().vigente and Encuesta.objects.get().vigente  # no dependen del documento
    assert Fragmento.objects.filter(documento_texto__documento__doc_id="d-1").exists()  # nada se borra


def test_los_resultados_solo_se_retiran_si_su_encuesta_viene_o_se_retira(
    conjunto: Any, settings: Any
) -> None:
    _importar(conjunto, settings)
    _importar(conjunto, settings, encuestas=[], encuestas_resultados=[])  # la encuesta no viene
    assert not EncuestaResultado.objects.filter(vigente=False).exists()
    dos = _con_manifiesto('{"n": 3}', encuestas_resultados=RESULTADOS[:2])
    importar_ok(_version(conjunto, settings, dos))
    assert not EncuestaResultado.objects.get(resultado_id="res_003").vigente  # su encuesta sí viene
    retira = _con_manifiesto(
        '{"retirar": {"encuestas": ["enc_a_oct26"]}}', encuestas=[], encuestas_resultados=[]
    )
    importar_ok(_version(conjunto, settings, retira))
    assert not Encuesta.objects.get().vigente
    assert not EncuestaResultado.objects.filter(vigente=True).exists()


# --- cuarentena


def test_un_ataque_sin_blanco_se_detiene_con_su_motivo_y_lo_demas_pasa(conjunto: Any, settings: Any) -> None:
    malo = _af(3, tipo="ataque", blanco="")
    _, r = _importar(conjunto, settings, afirmaciones=[_af(1), malo])
    assert (r.estado, r.filas_detenidas) == ("parcial", 1)
    assert not Afirmacion.objects.filter(afirmacion_id="lote_001-003").exists()
    assert Afirmacion.objects.filter(afirmacion_id="lote_001-001").exists()
    cuarentena = Cuarentena.objects.get()
    assert (
        cuarentena.estado_id == "pendiente"
        and cuarentena.registro_original["registro"]["afirmacion_id"] == "lote_001-003"
    )
    assert "blanco" in Validacion.objects.get(cuarentenas=cuarentena).detalle


def test_lo_detenido_no_retira_su_version_anterior(conjunto: Any, settings: Any) -> None:
    _importar(conjunto, settings)
    # la versión nueva trae la afirmación 1 rota (ataque sin blanco): conserva la anterior
    rota = _af(1, tipo="ataque", blanco="")
    _importar(conjunto, settings, afirmaciones=[rota, _af(2, "d-2", localizador="00:00:10")])
    a = Afirmacion.objects.get(afirmacion_id="lote_001-001")
    assert a.vigente is True and a.tipo_id == "vision"


def test_una_cita_directa_que_no_esta_en_el_texto_entra_por_verificar(conjunto: Any, settings: Any) -> None:
    # Contrato 1.2: entra ligada a su nota y su párrafo, por verificar y con el aviso en la carga.
    falsa = _af(1, forma="cita_directa", afirmacion="Prometo cien presas nuevas para todo el estado")
    _importar(conjunto, settings, afirmaciones=[falsa])
    a = Afirmacion.objects.get()
    assert a.estado_verificacion_id == "por_verificar_fuente" and a.fragmento_id is not None
    assert Validacion.objects.filter(regla_id="cita_no_coincide").exists()


# --- demanda (contrato 1.2)


def _senal(n: int, **cambios: str) -> dict[str, str]:
    return {
        "senal_id": f"prensa-2026-0001-d00{n}",
        "doc_id": "d-1",
        "localizador": "§1",
        "municipio": "32010",
        "tema": "agua",
        "asunto": "falta de agua en la colonia",
        "tipo": "queja",
        "formulada_por": "ciudadania",
        "fragmento": "El agua es un derecho",
        "notas": "",
        **cambios,
    }


def test_un_paquete_con_demanda_la_deja_en_oro_ligada_a_su_parrafo(conjunto: Any, settings: Any) -> None:
    _importar(conjunto, settings, demanda=[_senal(1), _senal(2, municipio="32056", tipo="peticion")])
    senales = DemandaCiudadana.objects.order_by("clave_paquete")
    assert [(s.clave_paquete, s.cvegeo, s.tipo_id, s.origen_registro_id) for s in senales] == [
        ("prensa-2026-0001-d001", "32010", "queja", "importado"),
        ("prensa-2026-0001-d002", "32056", "peticion", "importado"),
    ]
    s = senales[0]
    assert s.asunto == "falta de agua en la colonia" and s.vigente
    assert s.fragmento is not None and s.fragmento.localizador == "§1"
    assert s.fecha == s.documento.fecha  # la fecha de la nota (R11)


def test_un_paquete_sin_demanda_no_toca_la_demanda(conjunto: Any, settings: Any) -> None:
    _importar(conjunto, settings, demanda=[_senal(1)])
    miembros = _miembros()
    miembros["manifiesto.json"] = '{"v": 2}'
    importar_ok(_version(conjunto, settings, miembros))
    assert DemandaCiudadana.objects.get().vigente


def test_reimportar_corrige_por_id_retira_lo_que_falta_y_no_toca_lo_capturado_a_mano(
    conjunto: Any, settings: Any
) -> None:
    _importar(conjunto, settings, demanda=[_senal(1), _senal(2)])
    primera = DemandaCiudadana.objects.get(clave_paquete="prensa-2026-0001-d001")
    a_mano = DemandaCiudadana.objects.create(
        documento=primera.documento,
        tipo_id="queja",
        tema=primera.tema,
        cvegeo="32010",
        fecha=primera.fecha,
        origen_registro_id="persona",
    )
    miembros = _miembros(demanda=[_senal(1, asunto="agua cada 8 días")])
    miembros["manifiesto.json"] = '{"v": 2}'
    importar_ok(_version(conjunto, settings, miembros))
    assert DemandaCiudadana.objects.get(clave_paquete="prensa-2026-0001-d001").asunto == "agua cada 8 días"
    assert not DemandaCiudadana.objects.get(clave_paquete="prensa-2026-0001-d002").vigente
    assert DemandaCiudadana.objects.get(pk=a_mano.pk).vigente  # lo capturado a mano no se toca
    assert DemandaCiudadana.objects.count() == 3  # nada se borra
    assert DiscursoCambio.objects.filter(tabla="demanda_ciudadana").count() == 2


def test_una_senal_sobre_una_nota_de_veta_se_liga_a_su_parrafo_sin_tocar_la_nota(
    conjunto: Any, settings: Any
) -> None:
    # La nota la recolectó VETA (su primera versión es de otro conjunto): el paquete la lista, no la cambia.
    otro = Conjunto.objects.exclude(pk=conjunto.pk).first()
    v_veta = _version(otro, settings, {"recoleccion.json": "{}"})
    medio = Medio.objects.create(clave="medio_a", nombre="Medio A")
    nota = Documento.objects.create(
        doc_id="d-1",
        tipo_id="prensa",
        medio=medio,
        formato_id="nota",
        fecha="2026-11-20",
        titulo="Titular de VETA",
        url="https://a.mx/veta",
        version_id=v_veta,
        primera_version_id=v_veta,
    )
    texto = DocumentoTexto.objects.create(documento=nota, palabras=10, version_id=v_veta)
    Fragmento.objects.create(documento_texto=texto, localizador="§1", orden=2, texto="El agua es un derecho")
    _importar(conjunto, settings, demanda=[_senal(1)])
    nota.refresh_from_db()
    assert nota.titulo == "Titular de VETA"
    s = DemandaCiudadana.objects.get()
    assert (
        s.documento_id == nota.pk and s.fragmento is not None and s.fragmento.documento_texto_id == texto.pk
    )


# --- redes sociales y percepción (contrato 1.3)

DOC_REDES = _doc(
    3,
    doc_id="fb-1",
    tipo="redes",
    medio="Facebook",
    formato="publicacion",
    fecha="2026-11-20",
    titulo="Publicación en el grupo «Vecinos de A» (1200 miembros)",
    url="",
    actor_principal="",
)
TEXTO_REDES = "[titular] Publicación en el grupo\n[§1] Ya estamos hartos de los baches en la colonia.\n"


def _percepcion(n: int, **cambios: str) -> dict[str, str]:
    return {
        "percepcion_id": f"prensa-2026-0001-p00{n}",
        "lote_id": "prensa-2026-0001",
        "doc_id": "d-1",
        "localizador": "§1",
        "municipio": "32010",
        "sobre": "gobierno_estatal",
        "tono": "desfavorable",
        "quien": "ciudadania",
        "tema": "agua",
        "asunto": "no llega el agua",
        "fragmento": "El agua es un derecho",
        "notas": "",
        **cambios,
    }


def _paquete_redes(**tablas: Any) -> dict[str, str]:
    m = _miembros(
        documentos=[_doc(1), _doc(2), DOC_REDES],
        textos={"d-1": TEXTO_D1, "d-2": TEXTO_D2, "fb-1": TEXTO_REDES},
        **tablas,
    )
    m["manifiesto.json"] = '{"contrato": "1.3", "percepcion": {"filas": 2, "sha256": "x"}}'
    return m


def test_un_paquete_1_3_con_redes_demanda_y_percepcion_entra_completo(conjunto: Any, settings: Any) -> None:
    senal_redes = _senal(
        3, doc_id="fb-1", asunto="baches en la colonia", fragmento="Ya estamos hartos de los baches"
    )
    m = _paquete_redes(
        demanda=[_senal(1), senal_redes],
        percepcion=[
            _percepcion(1),
            _percepcion(
                2,
                doc_id="fb-1",
                municipio="",
                sobre="actor_a",
                tono="mixto",
                quien="partido_propio",
                fragmento="Ya estamos hartos de los baches en la colonia",
            ),
        ],
    )
    r = importar_ok(_version(conjunto, settings, m))
    assert r.estado == "completa" and r.filas_detenidas == 0
    fb = Documento.objects.get(doc_id="fb-1")
    assert (fb.tipo_id, fb.formato_id, fb.url, fb.medio.nombre) == ("redes", "publicacion", "", "Facebook")
    s = DemandaCiudadana.objects.get(clave_paquete="prensa-2026-0001-d003")
    assert (s.documento_id, s.cita, s.cita_coincide) == (fb.pk, "Ya estamos hartos de los baches", True)
    p1, p2 = Percepcion.objects.order_by("clave_paquete")
    assert (p1.cvegeo, p1.sobre, p1.tono, p1.quien, p1.tema.clave, p1.asunto) == (
        "32010",
        "gobierno_estatal",
        "desfavorable",
        "ciudadania",
        "agua",
        "no llega el agua",
    )
    assert p1.fragmento is not None and p1.fragmento.localizador == "§1" and p1.fecha == p1.documento.fecha
    assert (p1.origen_registro_id, p1.cita, p1.cita_coincide, p1.vigente) == (
        "importado",
        "El agua es un derecho",
        True,
        True,
    )
    assert p2.cvegeo is None and p2.documento_id == fb.pk and p2.quien == "partido_propio"
    assert p1.lote is None  # el lote del prototipo no es un lote de captura de VETA


def test_dos_publicaciones_de_redes_sin_url_entran_las_dos(conjunto: Any, settings: Any) -> None:
    otra = {**DOC_REDES, "doc_id": "fb-2", "titulo": "Publicación en el grupo «Vecinos de B» (90 miembros)"}
    m = _miembros(
        documentos=[_doc(1), _doc(2), DOC_REDES, otra],
        textos={"d-1": TEXTO_D1, "d-2": TEXTO_D2, "fb-1": TEXTO_REDES, "fb-2": TEXTO_REDES},
    )
    importar_ok(_version(conjunto, settings, m))
    assert set(Documento.objects.filter(url="").values_list("doc_id", flat=True)) == {"fb-1", "fb-2"}


def test_la_percepcion_se_sincroniza_por_id_y_no_toca_lo_capturado_a_mano(
    conjunto: Any, settings: Any
) -> None:
    importar_ok(_version(conjunto, settings, _paquete_redes(percepcion=[_percepcion(1), _percepcion(2)])))
    primera = Percepcion.objects.get(clave_paquete="prensa-2026-0001-p001")
    a_mano = Percepcion.objects.create(
        documento=primera.documento,
        tema=primera.tema,
        sobre="gobierno_estatal",
        tono="favorable",
        quien="medio",
        asunto="capturado en VETA",
        fecha=primera.fecha,
        origen_registro_id="persona",
    )
    m = _paquete_redes(percepcion=[_percepcion(1, tono="favorable")])
    importar_ok(_version(conjunto, settings, m))
    assert Percepcion.objects.get(clave_paquete="prensa-2026-0001-p001").tono == "favorable"
    assert not Percepcion.objects.get(clave_paquete="prensa-2026-0001-p002").vigente
    assert Percepcion.objects.get(pk=a_mano.pk).vigente
    assert Percepcion.objects.count() == 3  # nada se borra
    assert DiscursoCambio.objects.filter(tabla="percepcion").count() == 2
    # un paquete sin la tabla no toca la percepción
    importar_ok(_version(conjunto, settings, _paquete_redes()))
    assert Percepcion.objects.get(clave_paquete="prensa-2026-0001-p001").vigente


def test_un_paquete_con_un_contrato_desconocido_no_escribe_nada(conjunto: Any, settings: Any) -> None:
    m = _miembros()
    m["manifiesto.json"] = '{"contrato": "9.9"}'
    r = importar_ok(_version(conjunto, settings, m))
    assert r.estado == "detenida" and not Documento.objects.exists()


def test_la_lectura_de_senales_y_percepcion_no_trae_notas_ni_url(conjunto: Any, settings: Any) -> None:
    from django.db import connection

    from veta.entorno.adaptadores.orm.lectura import refrescar_lectura

    m = _paquete_redes(
        demanda=[_senal(1, notas="lo dijo Fulana Ficticia")],
        percepcion=[_percepcion(1, notas="lo dijo Fulana Ficticia")],
    )
    importar_ok(_version(conjunto, settings, m))
    refrescar_lectura()
    with connection.cursor() as c:
        for vista in ("lectura.demanda_senal", "lectura.percepcion"):
            c.execute(f"SELECT * FROM {vista}")  # noqa: S608 - nombre fijo de la prueba
            columnas = [d.name for d in c.description]
            filas = c.fetchall()
            assert len(filas) == 1 and "notas" not in columnas and "url" not in columnas
            assert "Fulana" not in repr(filas)
        c.execute("SELECT asunto, documento_tipo, medio_nombre, cita FROM lectura.demanda_senal")
        assert c.fetchone() == ("falta de agua en la colonia", "prensa", "Medio A", "El agua es un derecho")


def test_el_lector_de_la_conversacion_lee_la_percepcion_vigente_con_su_referencia(
    conjunto: Any, settings: Any
) -> None:
    from veta.entorno.adaptadores.orm.lector_conversacion import LectorConversacionOrm
    from veta.entorno.adaptadores.orm.lectura import refrescar_lectura

    m = _paquete_redes(
        percepcion=[
            _percepcion(1),
            _percepcion(2, doc_id="fb-1", municipio="", sobre="actor_a", tono="mixto", quien="partido_propio",
                        fragmento="Ya estamos hartos de los baches en la colonia"),
        ]
    )  # fmt: skip
    importar_ok(_version(conjunto, settings, m))
    refrescar_lectura()
    leidas = {p.sobre: p for p in LectorConversacionOrm().percepciones(None, None)}
    esperadas = {
        p.sobre: p for p in Percepcion.objects.filter(vigente=True).select_related("documento__medio")
    }
    assert set(leidas) == set(esperadas)
    for sobre, p in leidas.items():
        e = esperadas[sobre]
        assert (p.tono, p.quien, p.cvegeo, p.fecha) == (e.tono, e.quien, e.cvegeo, e.documento.fecha)
        titulo = "" if e.documento.tipo_id == "redes" else e.documento.titulo  # en redes, sin título (R5)
        assert p.medio == e.documento.medio.nombre and p.documento_titulo == titulo
    assert leidas["actor_a"].documento_tipo == "redes"
    # el municipio se filtra en la consulta: solo las de ese municipio, no las estatales
    del_municipio = LectorConversacionOrm().percepciones(None, None, "32010")
    assert {p.sobre for p in del_municipio} == {s for s, p in leidas.items() if p.cvegeo == "32010"}
    assert LectorConversacionOrm().percepciones(None, None, "32056") == []
    # el periodo deja fuera lo publicado después de `hasta`
    antes = min(p.fecha for p in leidas.values())
    assert {p.fecha for p in LectorConversacionOrm().percepciones(None, antes)} == {antes}


# --- actores


def test_un_actor_retirado_en_la_aplicacion_no_se_reactiva_con_un_paquete_nuevo(
    conjunto: Any, settings: Any
) -> None:
    _importar(conjunto, settings)
    Actor.objects.filter(clave="actor_b").update(activo=False, nombre="Nombre del operador")
    miembros = _miembros()
    miembros["manifiesto.json"] = '{"v": 2}'
    importar_ok(_version(conjunto, settings, miembros))
    b = Actor.objects.get(clave="actor_b")
    assert (b.activo, b.nombre) == (False, "Nombre del operador")


def test_un_actor_que_el_catalogo_trae_como_inactivo_entra_retirado_y_con_el_partido_como_nota(
    conjunto: Any, settings: Any
) -> None:
    miembros = _miembros()
    miembros["catalogos/actores.csv"] = _csv([{**ACTORES[0]}, {**ACTORES[1], "rol": "inactivo"}])
    importar_ok(_version(conjunto, settings, miembros))
    b = Actor.objects.get(clave="actor_b")
    assert b.activo is False and b.notas == "Partido según el prototipo: Partido Y"
    assert Actor.objects.get(clave="actor_a").notas == "Partido según el prototipo: Partido X"


def test_los_hechos_de_un_actor_retirado_siguen_entrando(conjunto: Any, settings: Any) -> None:
    _importar(conjunto, settings)
    Actor.objects.filter(clave="actor_a").update(activo=False)
    _importar(conjunto, settings, afirmaciones=[_af(1), _af(2, "d-2", localizador="00:00:10"), _af(4)])
    assert Afirmacion.objects.filter(afirmacion_id="lote_001-004", actor__clave="actor_a").exists()


# --- paquete mal formado


def test_un_paquete_sin_una_tabla_obligatoria_detiene_la_carga_y_no_escribe_en_oro(
    conjunto: Any, settings: Any
) -> None:
    m = _miembros()
    del m["tablas/documentos.csv"]
    v = _version(conjunto, settings, m)
    r = importar_ok(v)
    assert r.estado == "detenida"
    assert Documento.objects.count() == 0 and Actor.objects.filter(clave="actor_a").count() == 0
    assert Version.objects.get(pk=v).estado_id == "cuarentena"
    assert AvisoOrm.objects.filter(tipo_id="carga_detenida", referencia_id=v).exists()
    assert not OutboxOrm.objects.filter(evento="discurso.documentos_importados").exists()


def test_un_catalogo_de_actores_invalido_detiene_la_carga(conjunto: Any, settings: Any) -> None:
    m = _miembros()
    m["catalogos/actores.csv"] = _csv([{**ACTORES[0], "actor": "Clave Mala"}])
    r = importar_ok(_version(conjunto, settings, m))
    assert r.estado == "detenida" and Documento.objects.count() == 0


def test_un_paquete_que_no_es_un_zip_valido_detiene_la_carga(conjunto: Any, settings: Any) -> None:
    ruta = Path(settings.VETA_BRONCE_DIR) / "roto.zip"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(b"no es un zip")
    v = Version.objects.create(
        conjunto=conjunto,
        sha256="a" * 64,
        ruta="roto.zip",
        nombre_original="roto.zip",
        bytes=12,
        fecha_obtencion="2026-11-04T00:00:00Z",
        mecanismo_usado_id="M-08",
        obtenido_por="sistema",
        estado_id="recibida",
        ficha={},
    )
    r = importar_ok(v.pk)
    assert r.estado == "detenida"
    assert Validacion.objects.filter(carga__version=v, regla_id="formato_no_admitido").exists()


# --- el paquete real (se omite si no está a la mano)

RUTA_REAL = os.environ.get("VETA_PAQUETE_DISCURSO")


@pytest.mark.skipif(
    not RUTA_REAL or not Path(RUTA_REAL).is_file(), reason="VETA_PAQUETE_DISCURSO no apunta a un paquete"
)
def test_el_paquete_real_se_importa_completo_y_los_conteos_coinciden_con_sus_csv(
    conjunto: Any, settings: Any
) -> None:
    """Criterio de E2: los conteos de oro coinciden con las filas de cada CSV del paquete."""
    origen = Path(str(RUTA_REAL))
    datos = origen.read_bytes()
    sha = hashlib.sha256(datos).hexdigest()
    destino = Path(settings.VETA_BRONCE_DIR) / f"{sha}.zip"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(datos)
    v = Version.objects.create(
        conjunto=conjunto,
        sha256=sha,
        ruta=destino.name,
        nombre_original=origen.name,
        bytes=len(datos),
        fecha_obtencion="2026-11-04T00:00:00Z",
        mecanismo_usado_id="M-08",
        obtenido_por="sistema",
        estado_id="recibida",
        ficha={},
    )
    r = importar_ok(v.pk)
    assert r.estado == "completa" and r.filas_detenidas == 0, [
        (x.regla_id, x.detalle)
        for x in Validacion.objects.filter(carga_id=r.carga_id, accion_id="detener")[:5]
    ]
    with zipfile.ZipFile(origen) as z:

        def filas(nombre: str) -> int:
            return len(list(csv.DictReader(io.StringIO(z.read(f"tablas/{nombre}.csv").decode("utf-8-sig")))))

        esperados: dict[Any, int] = {
            Documento: filas("documentos"),
            Afirmacion: filas("afirmaciones"),
            Propuesta: filas("propuestas"),
            CifraCitada: filas("cifras_citadas"),
            Trayectoria: filas("trayectoria"),
            Encuesta: filas("encuestas"),
            EncuestaResultado: filas("encuestas_resultados"),
        }
    for modelo, n in esperados.items():
        assert modelo.objects.filter(vigente=True).count() == n, modelo.__name__
    assert Afirmacion.objects.filter(fragmento__isnull=True).count() == 0  # todas citan un fragmento exacto
    assert DiscursoCambio.objects.count() == 0
    # R8: los medios propios quedan marcados y no cuentan como cobertura independiente
    assert Medio.objects.filter(es_propio=True).exists()
