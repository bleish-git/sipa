#!/usr/bin/env bash
# SIPAdroid: compila una copia dei sorgenti su /home e genera
# sipadroid-<versione>-<YYYYMMDD>.apk.
set -Eeuo pipefail

BASE="$HOME/sipa-build"
VENV="$BASE/venv"

# Lo script si trova in sipa/android: la directory padre è la root di SIPA.
# È ancora possibile indicare esplicitamente una diversa root dei sorgenti.
case $# in
    0)
        SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
        SRC="$(cd -- "$SCRIPT_DIR/.." && pwd -P)"
        ;;
    1)
        SRC="$(cd -- "$1" && pwd -P)"
        ;;
    *)
        echo "Uso: bash build_apk.sh [/percorso/alla/cartella/sipa]" >&2
        exit 2
        ;;
esac
if [[ ! -f "$SRC/android/pyproject.toml" ]]; then
    echo "Non trovo android/pyproject.toml in $SRC" >&2
    exit 2
fi
if [[ ! -x "$VENV/bin/flet" || ! -x "$VENV/bin/python" ]]; then
    echo "Predisporre prima l'ambiente Flet in $VENV (Python 3.11+)." >&2
    exit 2
fi
command -v rsync >/dev/null || { echo "Installare rsync." >&2; exit 2; }

mkdir -p "$BASE"/{work,apk,tmp}
BASE="$(cd -- "$BASE" && pwd -P)"
case "$BASE/" in
    "$SRC/"*) echo "La directory di lavoro non deve essere dentro i sorgenti." >&2; exit 2 ;;
esac
case "$SRC/" in
    "$BASE/"*) echo "Indicare i sorgenti originali, fuori da $BASE." >&2; exit 2 ;;
esac

# Cache persistenti nella home; il venv non viene copiato dai sorgenti.
# Seleziona OpenJDK 17 solo per questa compilazione.
export JAVA_HOME="/usr/lib/jvm/java-17-openjdk-amd64"
if [[ ! -x "$JAVA_HOME/bin/java" || ! -x "$JAVA_HOME/bin/javac" ]]; then
    echo "OpenJDK 17 (JDK completo) non trovato in $JAVA_HOME." >&2
    exit 2
fi
export PATH="$VENV/bin:$JAVA_HOME/bin:$PATH"
export GRADLE_USER_HOME="$HOME/.gradle"
export PUB_CACHE="$HOME/.pub-cache"
export PIP_CACHE_DIR="$HOME/.cache/pip"
export UV_CACHE_DIR="$HOME/.cache/uv"
export XDG_CACHE_HOME="$HOME/.cache"
export TMPDIR="$BASE/tmp"
export TMP="$TMPDIR" TEMP="$TMPDIR"
export JAVA_TOOL_OPTIONS="${JAVA_TOOL_OPTIONS:+$JAVA_TOOL_OPTIONS }-Djava.io.tmpdir=\"$TMPDIR\""

# Riutilizza l'SDK Android in home, altrimenti lascia che Flet lo individui/installi.
unset ANDROID_HOME ANDROID_SDK_ROOT
if [[ -d "$HOME/Android/Sdk" ]]; then
    export ANDROID_HOME="$HOME/Android/Sdk"
elif [[ -d "$HOME/Android/sdk" ]]; then
    export ANDROID_HOME="$HOME/Android/sdk"
fi
if [[ -n "${ANDROID_HOME:-}" ]]; then
    export ANDROID_SDK_ROOT="$ANDROID_HOME"
fi
export ANDROID_USER_HOME="$HOME/.android"

# Una directory nuova impedisce di utilizzare file di build obsoleti.
WORK="$(mktemp -d "$BASE/work/sipa.XXXXXXXX")"
trap 'echo "Compilazione interrotta. Copia di lavoro conservata: $WORK" >&2' ERR

echo "Sorgenti: $SRC"
echo "Copia di lavoro: $WORK"
df -h "$SRC" "$BASE"
rsync -a --safe-links \
    --exclude='.git/' --exclude='.venv/' --exclude='venv/' \
    --exclude='.env/' --exclude='__pycache__/' --exclude='build/' \
    --exclude='.gradle/' --exclude='.dart_tool/' \
    "$SRC/" "$WORK/sipa/"

cd "$WORK/sipa/android"
version="$("$VENV/bin/python" -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"])')"
if [[ ! "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    echo "Versione non valida: $version" >&2
    exit 1
fi
date_tag="$(date +%Y%m%d)"
stage="$WORK/apk-stage"
mkdir -p "$stage"

echo "Compilazione SIPAdroid $version..."
"$VENV/bin/flet" build apk --output "$stage"

mapfile -d '' -t apks < <(find "$stage" -type f -name '*.apk' -print0)
if (( ${#apks[@]} != 1 )); then
    echo "Atteso un solo APK; trovati ${#apks[@]}. Verificare $stage" >&2
    exit 1
fi
destination="$BASE/apk/sipadroid-$version-$date_tag.apk"
mv -f -- "${apks[0]}" "$destination"
cd "$BASE"
# Rimuove esclusivamente la copia temporanea creata da questo script.
rm -rf -- "$WORK"
trap - ERR
echo "APK generato: $destination"
