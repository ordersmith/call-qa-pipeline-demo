#!/usr/bin/env bash
# Сценарий демо-конвейера: ./run_demo.sh [--all | --stage <имя> | --list]
cd "$(dirname "$0")"
PYTHON="${PYTHON:-python3}"
exec "$PYTHON" -X utf8 run_demo.py "$@"
