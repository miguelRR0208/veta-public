"""Configuración común de VETA. Los valores vienen de variables de entorno (.env fuera del repositorio).

Archivos por entorno: dev, test y demo. `base` no se usa directamente salvo para construir la imagen.
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]


def env(nombre: str, defecto: str = "") -> str:
    return os.environ.get(nombre, defecto)


def env_lista(nombre: str, defecto: str = "") -> list[str]:
    return [v.strip() for v in env(nombre, defecto).split(",") if v.strip()]


SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = False
ALLOWED_HOSTS = env_lista("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.gis",
    "django_otp",
    "django_otp.plugins.otp_totp",
    "django_q",
    # Módulos de VETA (ADR-012)
    "veta.plataforma",
    "veta.ingesta",
    "veta.territorial",
    "veta.gira",
    "veta.entorno",
    "veta.hallazgos",
    "veta.entregables",
    # Conexiones entre módulos independientes (gira y entorno), fuera de los dos.
    "config.conexiones.ConexionesConfig",
]

MIDDLEWARE = [
    # Primero: id de petición para todo el registro técnico (ADR-029).
    "veta.plataforma.adaptadores.registro.middleware.IdPeticionMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",
    # Transacción por petición con el contexto de seguridad por fila (RT-05); va después de OTP.
    "veta.plataforma.adaptadores.web.middleware.ContextoCampanaMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # C-58: reemplaza admin/base_site.html (listas buscables); admin va antes que las apps de VETA.
        "DIRS": [BASE_DIR / "config" / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# --- Base de datos (ADR-001, ADR-025)
# VETA_DB_ROL=owner solo para migrar (servicio `migrar`); la aplicación corre como veta_app.
_ROL = "owner" if env("VETA_DB_ROL") == "owner" else "app"
DATABASES = {
    "default": {
        "ENGINE": "veta.plataforma.adaptadores.orm.postgis",  # PostGIS con esquemas (ADR-025)
        "NAME": env("VETA_DB_NAME", "veta"),
        "USER": f"veta_{_ROL}",
        "PASSWORD": env(f"VETA_{_ROL.upper()}_PASSWORD"),
        "HOST": env("VETA_DB_HOST", "db"),
        "PORT": env("VETA_DB_PORT", "5432"),
        # La transacción por petición la abre ContextoCampanaMiddleware, que fija el SET LOCAL dentro de
        # ella; ATOMIC_REQUESTS solo envolvería la vista y dejaría el contexto fuera (ADR-025).
        "ATOMIC_REQUESTS": False,
        "CONN_MAX_AGE": 60,
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Contraseñas y sesión (RT-04)
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
SESSION_COOKIE_AGE = 8 * 60 * 60
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
OTP_TOTP_ISSUER = "VETA"
# El inicio de sesión (contraseña + TOTP) es el del panel; la SPA reutiliza esa sesión (E0).
LOGIN_URL = "admin:login"

# --- Idioma y zona horaria
LANGUAGE_CODE = "es-mx"
TIME_ZONE = "America/Mexico_City"
USE_I18N = True
USE_TZ = True

# --- Archivos estáticos (la SPA compilada y el panel; ADR-003)
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
# La SPA compilada (Vite, base /static/spa/) se copia a backend/spa en la imagen; index.html lo sirve la
# vista `spa` y los recursos van por los estáticos.
VETA_SPA_DIR = Path(env("VETA_SPA_DIR", str(BASE_DIR / "spa")))
STATICFILES_DIRS = [("spa", VETA_SPA_DIR)] if VETA_SPA_DIR.is_dir() else []
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# --- Volúmenes de datos (ADR-013, ADR-020); fuera del repositorio
VETA_BRONCE_DIR = Path(env("VETA_BRONCE_DIR", "/datos/bronce"))
VETA_TILES_DIR = Path(env("VETA_TILES_DIR", "/datos/tiles"))
VETA_EXPORTACIONES_DIR = Path(env("VETA_EXPORTACIONES_DIR", "/datos/exportaciones"))
VETA_RESPALDOS_DIR = Path(env("VETA_RESPALDOS_DIR", "/datos/respaldos"))
# Carpeta de entrada de M-08 (archivo aportado): en WSL, ~/veta-entrada montada en el contenedor.
VETA_ENTRADA_DIR = Path(env("VETA_ENTRADA_DIR", "/datos/entrada"))
# Cierre de E8: datos reales de actores fuera del repositorio (R9, ON-05). Si la carpeta está montada, sus
# semillas (`semillas/discurso/`) se usan en lugar de las plantillas ficticias de `catalogos/discurso/`.
VETA_PRIVADO_DIR = Path(env("VETA_PRIVADO_DIR")) if env("VETA_PRIVADO_DIR") else None
# Tamaño máximo de un archivo subido desde el panel (los paquetes de discurso pesan pocos MB; lo grande va por
# la carpeta de entrada).
VETA_SUBIDA_MAX_BYTES = int(env("VETA_SUBIDA_MAX_BYTES", str(50 * 1024 * 1024)))

# --- Respaldos (E6, ADR-032). La clave pública cifra; la privada solo la lee la prueba de restauración,
# montada en solo lectura desde ~/.config/veta/age/. El volcado usa el rol veta_respaldo (solo lectura, sin
# seguridad por fila), que crea `asegurar_rol_respaldo` en el servicio migrar.
VETA_RESPALDO_AGE_RECIPIENT = env("VETA_RESPALDO_AGE_RECIPIENT", "")
VETA_RESPALDO_CLAVE_PRIVADA = Path(env("VETA_RESPALDO_CLAVE_PRIVADA", "/run/veta/age/clave.txt"))
VETA_RESPALDO_DB_USUARIO = env("VETA_RESPALDO_DB_USUARIO", "veta_respaldo")
VETA_RESPALDO_DB_CONTRASENA = env("VETA_RESPALDO_PASSWORD", "")
VETA_RESPALDO_DB_NOMBRE = ""  # vacío = la base de la aplicación (las pruebas apuntan a la de pruebas)
VETA_PG_BIN = Path(env("VETA_PG_BIN", "/usr/lib/postgresql/18/bin"))

# Entidades que carga VETA (claves INEGI de 2 dígitos, ADR-016). Hoy solo Zacatecas; crecer a otros estados
# es cambiar esta lista, no el código (RF-G-06).
VETA_ENTIDADES = env_lista("VETA_ENTIDADES", "32")

# --- Salida a la red de los revisores de fuentes (E6, RT-06). Cada conjunto puede ajustar la espera, el
# tiempo y el tamaño en su configuración. La verificación de certificados no tiene interruptor.
VETA_RED_AGENTE = env("VETA_RED_AGENTE", "VETA/0.1 (consulta de datos publicos agregados; pocas peticiones)")
VETA_RED_ESPERA_S = float(env("VETA_RED_ESPERA_S", "5"))  # entre peticiones al mismo sitio
VETA_RED_TIEMPO_ESPERA_S = float(env("VETA_RED_TIEMPO_ESPERA_S", "60"))  # por lectura
VETA_RED_TIEMPO_TOTAL_S = float(env("VETA_RED_TIEMPO_TOTAL_S", "900"))  # por descarga, sin reanudar
VETA_RED_MAX_MB = int(env("VETA_RED_MAX_MB", "500"))
VETA_RED_INTERMEDIOS = BASE_DIR / "veta" / "ingesta" / "adaptadores" / "red" / "certificados_intermedios.pem"
# Solo las pruebas permiten HTTP hacia el propio equipo (servidor local de prueba).
VETA_RED_PERMITIR_LOCAL = False

# --- Registro técnico en JSON a la salida estándar (ADR-029). La bitácora de negocio va aparte (RT-07).
_REGISTRO = "veta.plataforma.adaptadores.registro.formato"
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"contexto": {"()": f"{_REGISTRO}.FiltroContexto"}},
    "formatters": {"json": {"()": f"{_REGISTRO}.FormateadorJson"}},
    "handlers": {
        "salida": {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stdout",
            "formatter": "json",
            "filters": ["contexto"],
        }
    },
    "root": {"handlers": ["salida"], "level": env("VETA_NIVEL_REGISTRO", "INFO")},
    "loggers": {
        "django.db.backends": {"level": "WARNING"},
        "django-q": {"handlers": ["salida"], "level": "INFO", "propagate": False},
    },
}

# --- Cola de tareas dentro de la aplicación (ADR-006): Django-Q2 con la base como intermediario
Q_CLUSTER = {
    "name": "veta",
    "orm": "default",
    "workers": 2,
    # E6: un respaldo del volumen bronce o una prueba de restauración pueden pasar de 10 minutos; `retry` debe
    # ser mayor que `timeout` para que una tarea larga no se entregue dos veces.
    "timeout": 3600,
    "retry": 3900,
    "max_attempts": 3,
    "catch_up": True,  # si el equipo estuvo apagado, las tareas vencidas corren al encender
    "save_limit": 500,
    "label": "Tareas",
}

# --- E10, sesión 4: video y transcripción (IC-10, ADR-034)
# Modelos de Whisper: volumen del transcriptor. Audio temporal: fuera de los volúmenes (se borra solo).
VETA_TRANSCRIPCION_MODELOS = Path(env("VETA_TRANSCRIPCION_MODELOS", "/datos/modelos"))
VETA_TRANSCRIPCION_TMP = Path(env("VETA_TRANSCRIPCION_TMP", "/tmp/veta-audio"))  # noqa: S108
VETA_TRANSCRIPCION_HILOS = int(env("VETA_TRANSCRIPCION_HILOS", "0"))  # 0 = automático
VETA_NODE = env("VETA_NODE", "/usr/local/bin/node")  # motor de JavaScript de yt-dlp para YouTube
# Segundo clúster de Django-Q2 (Q_CLUSTER_NAME=transcriptor): uno a la vez y sin reintentos automáticos (una
# falla queda en «error» y el operador decide). `retry` mayor que `timeout` para no entregar dos veces.
Q_CLUSTER["ALT_CLUSTERS"] = {
    "transcriptor": {"workers": 1, "timeout": 6 * 3600, "retry": 6 * 3600 + 600, "max_attempts": 1},
}
