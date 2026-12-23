#!/usr/bin/env bash
# VETA · verificación local. Sustituye a la CI (decisión del 2 nov 2026: no hay CI).
# Corre lo mismo que pedía la definición de terminado antes de subir a RamaMiguel:
#   backend: ruff, formato, mypy, import-linter, migraciones al día y pytest contra PostGIS real (incluye
#            la instantánea del OpenAPI y la suite de RT-05);
#   frontend: tipos de la API al día con el OpenAPI, tsc, ESLint, Vitest y Playwright con axe a 390 y
#             1366 px;
#   y gitleaks sobre todo el historial.
#
# Uso (en WSL, desde cualquier carpeta):  bash scripts/verificar.sh
# Sale con 0 si todo pasa; si no, con el número de pasos que fallaron.
set -uo pipefail
cd "$(dirname "$0")/.."

PLAYWRIGHT="mcr.microsoft.com/playwright:v1.64.1-noble@sha256:2f05f8a734509a7b3f26a912639488ee08f58a7b292d14d62271bcff9038768f"
GITLEAKS="zricethezav/gitleaks:v8.30.1@sha256:c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f"
DC=(docker compose -f compose.yaml -f compose.dev.yaml)
EN_WEB=("${DC[@]}" run --rm --no-deps -e DJANGO_SETTINGS_MODULE=config.settings.test web)
EN_FRONT=(docker run --rm -u "$(id -u):$(id -g)" -e HOME=/tmp -v "$PWD/frontend":/frontend
  -v "$PWD/backend/openapi.json":/backend/openapi.json:ro -w /frontend veta-frontend:local)

fallas=0
paso() {
  local nombre=$1
  shift
  echo "▶ ${nombre}"
  if "$@"; then
    echo "  ✔ ${nombre}"
  else
    echo "  ✘ ${nombre}"
    fallas=$((fallas + 1))
  fi
}

echo "Preparando la base y la imagen de desarrollo…"
"${DC[@]}" up -d --wait db >/dev/null 2>&1 || { echo "No arrancó la base (¿Docker y ~/.config/veta/.env?)"; exit 1; }
"${DC[@]}" build -q web frontend || { echo "No se construyeron las imágenes de desarrollo"; exit 1; }
"${EN_FRONT[@]}" pnpm install --frozen-lockfile --silent || { echo "No se instalaron las dependencias del frontend"; exit 1; }

# Regenera los tipos y compara el archivo antes y después (no contra git): así no falla por cambios aún
# sin commit, y sí detecta tipos que se quedaron atrás del OpenAPI.
tipos_api_al_dia() {
  local antes despues
  antes=$(sha256sum frontend/src/api/esquema.ts | cut -d' ' -f1)
  "${EN_FRONT[@]}" pnpm --silent api >/dev/null || return 1
  despues=$(sha256sum frontend/src/api/esquema.ts | cut -d' ' -f1)
  [ "$antes" = "$despues" ] || { echo "  esquema.ts no estaba al día: ya se regeneró; revísalo y súbelo"; return 1; }
}

paso "ruff" "${EN_WEB[@]}" ruff check .
paso "formato" "${EN_WEB[@]}" ruff format --check .
paso "mypy" "${EN_WEB[@]}" mypy .
paso "import-linter (reglas de la arquitectura)" "${EN_WEB[@]}" lint-imports
paso "migraciones al día" "${DC[@]}" run --rm --no-deps -e VETA_DB_ROL=owner web \
  python manage.py makemigrations --check --dry-run
# E5: las pruebas del exportador imprimen la vista de impresión de la SPA compilada (frontend/dist).
paso "SPA compilada (vistas de impresión)" "${EN_FRONT[@]}" pnpm --silent build
paso "pytest contra PostGIS real" "${EN_WEB[@]}" pytest -q -p no:cacheprovider --create-db
paso "tipos de TypeScript al día con el OpenAPI" tipos_api_al_dia
paso "tsc" "${EN_FRONT[@]}" pnpm --silent tipos
paso "ESLint" "${EN_FRONT[@]}" pnpm --silent lint
paso "Vitest" "${EN_FRONT[@]}" pnpm --silent prueba
paso "Playwright con axe (390 y 1366 px)" docker run --rm -u "$(id -u):$(id -g)" -e HOME=/tmp -e CI=1 --ipc=host   -v "$PWD/frontend":/frontend -w /frontend "$PLAYWRIGHT" node_modules/.bin/playwright test
paso "gitleaks (todo el historial)" docker run --rm -u "$(id -u):$(id -g)" -v "$PWD":/repo -w /repo \
  "$GITLEAKS" git . --no-banner --redact

echo
if [ "$fallas" -eq 0 ]; then
  echo "✔ Todo en verde: se puede subir a RamaMiguel."
else
  echo "✘ ${fallas} paso(s) fallaron: corrige antes de subir."
fi
exit "$fallas"
