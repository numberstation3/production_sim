#!/usr/bin/env bash
# Startet den Simulator. Beim ersten Mal werden Pakete geladen und die Oberfläche gebaut.
# Alle Angaben gehen an das Programm weiter, zum Beispiel:
#   ./start.sh --demo            Demo-Zelle ohne TwinCAT
#   ./start.sh --demo umsetzen   Beispiel „Links nach rechts“ ohne TwinCAT
#   ./start.sh --help            alle Möglichkeiten
set -euo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
export PATH="$HOME/.local/bin:$PATH"

need() {
  command -v "$1" >/dev/null && return
  echo "Das Programm „$1“ fehlt. $2" >&2
  exit 1
}

need uv "Installation: https://docs.astral.sh/uv/getting-started/installation/"

# Oberfläche bauen, wenn es sie noch nicht gibt oder ihre Quellen neuer sind
(
  cd "$root/frontend"
  if [[ ! -f dist/index.html || -n $(find src index.html package.json vite.config.ts -newer dist/index.html -print -quit) ]]; then
    need npm "Es gehört zu Node.js ab Version 22.12: https://nodejs.org"
    if [[ ! -f node_modules/.package-lock.json || package-lock.json -nt node_modules/.package-lock.json ]]; then
      npm ci --no-fund --no-audit
    fi
    npm run build
  fi
)

exec uv run --project "$root/backend" python -m prodsim "$@"
