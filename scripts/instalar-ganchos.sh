#!/usr/bin/env bash
# VETA · instala el gancho previo al commit: gitleaks revisa lo que está en el área de preparación y
# detiene el commit si encuentra un secreto (R9, RT-06). Correr una vez por clon:
#   bash scripts/instalar-ganchos.sh
set -euo pipefail
cd "$(dirname "$0")/.."

cat > .git/hooks/pre-commit <<'GANCHO'
#!/usr/bin/env bash
# Gancho de VETA (scripts/instalar-ganchos.sh): busca secretos en lo preparado para el commit.
set -euo pipefail
GITLEAKS="zricethezav/gitleaks:v8.30.1@sha256:c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f"
raiz=$(git rev-parse --show-toplevel)
if ! docker run --rm -u "$(id -u):$(id -g)" -v "$raiz":/repo -w /repo "$GITLEAKS" \
    git . --pre-commit --staged --no-banner --redact; then
  echo "✘ gitleaks encontró un posible secreto: el commit se detuvo. Quítalo y vuelve a intentar."
  exit 1
fi
GANCHO
chmod +x .git/hooks/pre-commit
echo "✔ Gancho instalado en .git/hooks/pre-commit"
