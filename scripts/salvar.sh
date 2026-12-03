#!/usr/bin/env bash
# Uso: ./scripts/salvar.sh "mensagem do commit"
# Faz commit de tudo e envia para o GitHub (origin/main).
set -euo pipefail

mensagem="${1:-Atualiza workspace}"

cd "$(dirname "$0")/.."

git add -A

if git diff --cached --quiet; then
  echo "Nada para commitar — workspace já está sincronizado."
else
  git commit -m "$mensagem"
fi

git push origin main
echo "✅ Sincronizado com https://github.com/gpt1towrdfs-code/arena-ia"
