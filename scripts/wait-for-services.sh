#!/usr/bin/env sh
set -eu

for _ in $(seq 1 60); do
  if curl -fsS http://localhost:8000/health >/dev/null; then
    exit 0
  fi
  sleep 2
done

echo "FleetRelay API did not become ready" >&2
exit 1

