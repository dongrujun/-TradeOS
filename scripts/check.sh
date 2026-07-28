#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "[1/4] Python syntax"
python3 -m compileall -q backend/app backend/scripts backend/tests

echo "[2/4] JavaScript syntax"
while IFS= read -r file; do
  node --check "$file" >/dev/null
done < <(find frontend -type f -name '*.js' | sort)

echo "[3/4] Core tests"
(
  cd backend
  PYTHONPATH=. pytest -q tests/test_v7_foreign_trade_upgrade.py
)

echo "[4/4] Secret and private-address scan"
if rg -n '45\.145\.229\.8|domexyz\.com|BEGIN (RSA |OPENSSH |EC )?PRIVATE KEY|gh[pousr]_[A-Za-z0-9]{20,}|(^|[^A-Za-z0-9])sk-[A-Za-z0-9_-]{20,}' . \
  -g '!LICENSE' -g '!scripts/check.sh' -g '!**/.git/**'; then
  echo "发现可能不应公开的内容"
  exit 1
fi

echo "All checks passed."
