#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -ne 1 ]; then
  echo "用法: $0 <GitHub仓库URL>"
  echo "示例: $0 git@github.com:your-name/chanzi-tradeos.git"
  exit 1
fi

REPO_URL="$1"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

./scripts/check.sh

git init -b main

git add .
git commit -m "feat: open source Chanzi TradeOS"

git remote remove origin 2>/dev/null || true
git remote add origin "$REPO_URL"
git push -u origin main
