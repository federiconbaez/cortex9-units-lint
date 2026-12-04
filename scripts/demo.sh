#!/usr/bin/env bash
# Demo de aceptación: unitslint sobre el proyecto con 15 bugs sembrados (sale 1) y sobre el limpio (sale 0).
set -euo pipefail
cd "$(dirname "$0")/.."
echo "== unitslint sobre examples/sembrados (15 bugs sembrados, sale 1)"
set +e; unitslint check examples/sembrados; rc=$?; set -e
[ "$rc" -eq 1 ] || { echo "se esperaba código 1 y salió $rc"; exit 1; }
echo "== unitslint sobre examples/limpio (sale 0)"
unitslint check examples/limpio
echo "== aceptación"
python -m pytest -q -s tests/test_acceptance.py | grep -oE 'RESULTADO .*|[0-9]+ (passed|failed).*'
