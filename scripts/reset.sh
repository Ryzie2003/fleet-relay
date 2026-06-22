#!/usr/bin/env sh
set -eu
curl -fsS -X POST http://localhost:8000/api/demo/reset
printf "\n"

