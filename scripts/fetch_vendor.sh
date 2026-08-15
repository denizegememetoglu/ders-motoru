#!/usr/bin/env bash
# Fetch the vendored runtimes into engine/vendor/ (gitignored).
#
#   katex/    KaTeX dist (css + js + fonts)          — formula blocks
#   pyodide/  pyodide-core (no scientific packages)  — code blocks
#   fsrs/     ts-fsrs bundled from node_modules      — spaced repetition
#
# Versions are pinned below. Downloaded archive checksums are recorded in
# scripts/VERSIONS.lock on first fetch and verified on every fetch after
# that, so a changed upstream artifact fails loudly instead of silently.
#
# This is a dev/build-time script: the served app itself never touches the
# network.
set -euo pipefail

KATEX_VERSION="0.16.21"
PYODIDE_VERSION="0.26.4"

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENDOR="$ROOT/engine/vendor"
LOCK="$ROOT/scripts/VERSIONS.lock"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

KATEX_URL="https://github.com/KaTeX/KaTeX/releases/download/v${KATEX_VERSION}/katex.tar.gz"
PYODIDE_URL="https://github.com/pyodide/pyodide/releases/download/${PYODIDE_VERSION}/pyodide-core-${PYODIDE_VERSION}.tar.bz2"

# checksum bookkeeping ------------------------------------------------------
lock_get() { grep "^$1 " "$LOCK" 2>/dev/null | awk '{print $2}' || true; }
lock_set() {
  local key="$1" val="$2"
  touch "$LOCK"
  grep -v "^${key} " "$LOCK" > "$LOCK.tmp" || true
  printf '%s %s\n' "$key" "$val" >> "$LOCK.tmp"
  sort "$LOCK.tmp" > "$LOCK"
  rm -f "$LOCK.tmp"
}
verify_or_record() {
  local key="$1" file="$2"
  local sum expected
  sum="$(sha256sum "$file" | awk '{print $1}')"
  expected="$(lock_get "$key")"
  if [ -z "$expected" ]; then
    lock_set "$key" "$sum"
    echo "  lock: $key $sum (recorded)"
  elif [ "$sum" != "$expected" ]; then
    echo "HATA: $key checksum değişti (beklenen $expected, gelen $sum)" >&2
    echo "Upstream artefakt değişmiş — bilerek güncelliyorsan VERSIONS.lock satırını sil." >&2
    exit 1
  fi
}

mkdir -p "$VENDOR"

# KaTeX ---------------------------------------------------------------------
if [ -f "$VENDOR/katex/katex.min.js" ]; then
  echo "katex: zaten var, atlanıyor"
else
  echo "katex ${KATEX_VERSION} indiriliyor..."
  curl -fL --retry 3 -o "$TMP/katex.tar.gz" "$KATEX_URL"
  verify_or_record "katex-${KATEX_VERSION}.tar.gz" "$TMP/katex.tar.gz"
  tar -xzf "$TMP/katex.tar.gz" -C "$TMP"
  mkdir -p "$VENDOR/katex/contrib"
  cp "$TMP/katex/katex.min.css" "$TMP/katex/katex.min.js" "$VENDOR/katex/"
  cp "$TMP/katex/contrib/auto-render.min.js" "$VENDOR/katex/contrib/"
  cp -r "$TMP/katex/fonts" "$VENDOR/katex/"
  echo "  ok: $(du -sh "$VENDOR/katex" | cut -f1)"
fi

# Pyodide core --------------------------------------------------------------
if [ -f "$VENDOR/pyodide/pyodide.js" ]; then
  echo "pyodide: zaten var, atlanıyor"
else
  echo "pyodide-core ${PYODIDE_VERSION} indiriliyor..."
  curl -fL --retry 3 -o "$TMP/pyodide.tar.bz2" "$PYODIDE_URL"
  verify_or_record "pyodide-core-${PYODIDE_VERSION}.tar.bz2" "$TMP/pyodide.tar.bz2"
  tar -xjf "$TMP/pyodide.tar.bz2" -C "$TMP"
  rm -rf "$VENDOR/pyodide"
  mv "$TMP/pyodide" "$VENDOR/pyodide"
  echo "  ok: $(du -sh "$VENDOR/pyodide" | cut -f1)"
fi

# ts-fsrs bundle ------------------------------------------------------------
echo "ts-fsrs bundle..."
if [ ! -d "$ROOT/node_modules/ts-fsrs" ]; then
  echo "HATA: node_modules/ts-fsrs yok — önce 'npm install' çalıştır." >&2
  exit 1
fi
mkdir -p "$VENDOR/fsrs"
"$ROOT/node_modules/.bin/esbuild" --bundle --format=esm --minify \
  --outfile="$VENDOR/fsrs/fsrs.js" "$ROOT/node_modules/ts-fsrs/dist/index.mjs"
TS_FSRS_VERSION="$(node -p "require('$ROOT/node_modules/ts-fsrs/package.json').version")"
lock_set "ts-fsrs" "$TS_FSRS_VERSION"
lock_set "katex" "$KATEX_VERSION"
lock_set "pyodide" "$PYODIDE_VERSION"
echo "  ok: ts-fsrs@$TS_FSRS_VERSION → vendor/fsrs/fsrs.js"

echo "vendor hazır: $(du -sh "$VENDOR" | cut -f1)"
