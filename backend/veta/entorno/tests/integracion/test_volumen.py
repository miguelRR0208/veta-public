"""Ruta `/api/entorno/volumen` (C-38) contra PostGIS: notas de bronce con las búsquedas que las encontraron.

Datos sintéticos (actores y medios ficticios); lo esperado sale de ellos. La ruta es pública entre campañas:
responde sin campaña activa.
"""

from datetime import datetime, time, timedelta
from typing import Any

import pytest
from django.apps import apps
from django.test import Client
from django.utils import timezone

from veta.entorno.adaptadores.orm.discurso import Medio, TemaDiscurso
from veta.entorno.adaptadores.orm.recoleccion import (
    BusquedaDiscurso,
    DocumentoCrudo,
    DocumentoCrudoBusqueda,
)
from veta.entorno.dominio import volumen as dominio

Actor = apps.get_model("plataforma", "Actor")

pytestmark = pytest.mark.django_db(transaction=True)


def _crear(doc_id: str, dia: Any, medio: Medio, busquedas: list[BusquedaDiscurso], **campos: Any) -> None:
    momento = timezone.make_aware(datetime.combine(dia, time(12)))
    doc = DocumentoCrudo.objects.create(
        doc_id=doc_id,
        mecanismo_id=campos.pop("mecanismo", "google_news"),
        titulo=f"Titular {doc_id}",
        medio=medio,
        fecha_publicacion=momento,
        **campos,
    )
    for b in busquedas:
        DocumentoCrudoBusqueda.objects.create(documento_crudo=doc, busqueda=b)


def test_volumen_cuenta_las_notas_por_busqueda_y_marca_el_medio_propio(
    catalogos: None, actores_base: dict[str, int], cliente_verificado: Client
) -> None:
    hoy = timezone.localdate()
    en_curso = dominio.semana(hoy)
    cerrada = en_curso - timedelta(weeks=1)
    uno = Medio.objects.create(
        clave="diario_uno", nombre="Diario Uno", dominio="uno.example", metodo_id="web"
    )
    propio = Medio.objects.create(
        clave="medio_p", nombre="Medio P", dominio="p.example", metodo_id="web", es_propio=True
    )
    agua = TemaDiscurso.objects.create(clave="agua", descripcion="Agua y presas")
    de_actor = BusquedaDiscurso.objects.create(
        tipo_id="actor",
        mecanismo_id="google_news",
        consulta='"Candidato A"',
        actor_id=actores_base["candidato_a"],
    )
    de_sitio = BusquedaDiscurso.objects.create(
        tipo_id="termino_sitio",
        mecanismo_id="wordpress",
        consulta="Rival A",
        sitio="p.example",
        actor_id=actores_base["rival_a"],
    )
    de_tema = BusquedaDiscurso.objects.create(
        tipo_id="municipio_tema",
        mecanismo_id="google_news",
        consulta="agua Fresnillo",
        cvegeo="32010",
        tema=agua,
    )
    for i in range(3):
        _crear(f"a-{i}", cerrada + timedelta(days=i), uno, [de_actor])
    _crear("at-1", cerrada, uno, [de_actor, de_tema])  # la encontraron dos búsquedas: cuenta una vez
    _crear("p-1", cerrada + timedelta(days=1), propio, [de_sitio], mecanismo="wordpress")
    _crear("t-1", en_curso, uno, [de_tema])
    _crear("video-1", cerrada, uno, [], mecanismo="youtube")  # no es una nota de prensa
    DocumentoCrudo.objects.create(
        doc_id="sin-fecha", mecanismo_id="google_news", titulo="Sin fecha", medio=uno
    )

    r = cliente_verificado.get("/api/entorno/volumen")
    assert r.status_code == 200
    v = r.json()
    assert v["aviso"] == "Conteo automático de notas, no es una encuesta"
    assert "Búsquedas automáticas" in v["fuente"] and "Nadie las ha leído" in v["nota"]
    assert v["corte"] is not None
    assert len(v["semanas"]) == dominio.SEMANAS_POR_OMISION and v["semanas"][-1] == en_curso.isoformat()
    assert v["en_curso"] == en_curso.isoformat()
    assert (v["total"]["notas"], v["total"]["medio_propio"]) == (6, 1)
    assert [c["notas"] for c in v["total"]["semanas"][-2:]] == [5, 1]
    actores = {s["clave"]: s for s in v["por_actor"]}
    assert (actores["candidato_a"]["nombre"], actores["candidato_a"]["notas"]) == ("Candidato A", 4)
    assert (actores["rival_a"]["notas"], actores["rival_a"]["medio_propio"]) == (1, 1)
    assert [(s["clave"], s["nombre"], s["notas"]) for s in v["por_tema"]] == [("agua", "Agua y presas", 2)]
    assert [(s["clave"], s["notas"]) for s in v["por_municipio"]] == [("32010", 2)]
    assert [(m["nombre"], m["medio_propio"], m["notas"]) for m in v["medios"]] == [
        ("Diario Uno", False, 5),
        ("Medio P", True, 1),
    ]
    assert [(c["tema"], c["cvegeo"], c["notas"]) for c in v["tema_municipio"]] == [("agua", "32010", 2)]
    u = v["ultima_cerrada"]
    assert (u["semana"], u["notas"], u["medio_propio"]) == (cerrada.isoformat(), 5, 1)
    assert (u["tema"], u["tema_nombre"], u["tema_notas"]) == ("agua", "Agua y presas", 1)
    assert v["notas_en_curso"] == 1
    assert v["regla"] == {"umbral": 2.0, "semanas_previas": 2, "minimo": 5}
    # Cinco notas en la semana cerrada abren la cobertura, pero sin semanas anteriores cubiertas no hay pico.
    assert v["cobertura_desde"] == cerrada.isoformat() and v["picos"] == []


def test_volumen_valida_las_semanas_y_exige_sesion(catalogos: None, cliente_verificado: Client) -> None:
    assert cliente_verificado.get("/api/entorno/volumen?semanas=4").json()["total"]["notas"] == 0
    assert cliente_verificado.get("/api/entorno/volumen?semanas=3").status_code == 422
    assert cliente_verificado.get("/api/entorno/volumen?semanas=27").status_code == 422
    assert Client().get("/api/entorno/volumen").status_code == 401
