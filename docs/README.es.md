# VETA

Plataforma reutilizable de inteligencia para campañas, construida con datos públicos agregados. Tiene tres
módulos: inteligencia territorial, gira y gestión, y entorno político. Un motor de hallazgos los cruza y produce
oraciones con evidencia rastreable.

Estado: en desarrollo activo (fases E0 a E10 implementadas).

## Arranque (WSL, Ubuntu)

Requisitos: Docker Desktop con la integración de WSL activada para la distribución, y el repositorio clonado en
el sistema de archivos de WSL (`~/veta`), nunca en una carpeta de Windows (ADR-020).

```bash
# 1. Secretos fuera del repositorio
mkdir -p ~/.config/veta && cp .env.example ~/.config/veta/.env && chmod 600 ~/.config/veta/.env
#    llena DJANGO_SECRET_KEY, POSTGRES_PASSWORD, VETA_OWNER_PASSWORD y VETA_APP_PASSWORD

# 2. Demostración (gunicorn, worker y la SPA compilada dentro de la imagen)
docker compose up -d --build
#    entrar: http://127.0.0.1:8000/ (manda al inicio de sesión del panel: contraseña + TOTP)

# 3. Desarrollo (Django con recarga, dependencias de desarrollo y Vite)
docker compose -f compose.yaml -f compose.dev.yaml up -d --build
#    entrar: http://127.0.0.1:5173/admin/login/ y luego http://127.0.0.1:5173/
```

Servicios: `db` (PostgreSQL 18 + PostGIS 3.6), `migrar` (aplica las migraciones como `veta_owner`, siembra
catálogos, programa tareas y termina), `web` (Django; sirve la SPA), `worker` (Django-Q2, Playwright,
Tippecanoe) y, en desarrollo, `frontend` (Vite). Los puertos solo escuchan en `127.0.0.1`: web en 8000, Vite
en 5173 y base en 5432.

Frontend (`frontend/`): React, Vite, TypeScript, Tailwind y Radix. Los tipos de la API se generan del OpenAPI
(`pnpm api`); no se editan a mano.

## Dónde está cada cosa

| Ruta | Qué es |
| --- | --- |
| `backend/config/` | Settings por entorno (`dev`, `test`, `demo`), URLs, WSGI |
| `backend/veta/<módulo>/` | Los 7 módulos: `plataforma`, `ingesta`, `territorial`, `gira`, `entorno`, `hallazgos` y `entregables`. Cada uno con `dominio`, `aplicacion`, `puertos` y `adaptadores` |
| `backend/veta/compartido/` | Tipos de dominio comunes, sin Django |
| `frontend/` | SPA: `src/` (armazón, cliente de la API, tema) y `tests/` (Vitest y Playwright) |
| `docker/` | Imágenes de la aplicación y del frontend, y arranque de la base |
| `scripts/` | `verificar.sh` (revisiones locales; no hay CI) e `instalar-ganchos.sh` (gitleaks antes de cada commit) |

La documentación (decisiones de arquitectura, modelo de datos, documentos por módulo) vive fuera del
repositorio.

## Verificar antes de subir

```bash
bash scripts/instalar-ganchos.sh   # una vez por clon
bash scripts/verificar.sh          # backend, frontend (tsc, ESLint, Vitest, Playwright con axe) y gitleaks
```

## Comandos del operador

```bash
docker compose exec web python manage.py crear_operador --usuario <nombre>   # TOTP con QR en la terminal
docker compose exec web python manage.py crear_campana_demo --operador <nombre>
```

## Reglas

Nunca entran al repositorio datos, archivos originales, respaldos, secretos ni documentos del proyecto (R9).
