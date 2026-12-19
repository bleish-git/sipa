#!/bin/bash

set -e

cd "$(dirname "$0")"

VERSION=$(python -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"])')
DATA=$(date +%Y%m%d)

flet build apk --artifact "sipadroid-${VERSION}-${DATA}"
