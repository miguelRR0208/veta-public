from django.contrib import admin
from django.urls import path, re_path
from django_otp.admin import OTPAdminSite

from config.api import api
from veta.plataforma.adaptadores.api.salud import salud
from veta.plataforma.adaptadores.web.spa import spa
from veta.territorial.adaptadores.web.tiles import tiles

# El panel exige contraseña y código TOTP (RT-04).
admin.site.__class__ = OTPAdminSite
admin.site.site_header = "VETA · panel del operador"
admin.site.site_title = "VETA"
admin.site.index_title = "Uso interno"

urlpatterns = [
    path("salud", salud, name="salud"),
    path("api/", api.urls),
    path("admin/", admin.site.urls),
    # Mapa base local (ADR-042): PMTiles por rangos, tipografías e íconos del volumen `tiles`.
    path("tiles/<path:ruta>", tiles, name="tiles"),
    # Todo lo demás es la SPA (ADR-003); la API, el panel, el mapa base, los estáticos y la salud van antes.
    re_path(r"^(?!api/|admin/|tiles/|static/|salud$).*$", spa, name="spa"),
]
