#!/usr/bin/env sh
set -eu

./scripts/wait-for-services.sh
curl -fsS -X POST http://localhost:8000/api/demo/reset >/dev/null
delivery_json=$(curl -fsS -X POST http://localhost:8000/api/demo/start)
delivery_id=$(printf "%s" "$delivery_json" | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')
echo "Started delivery $delivery_id"

for _ in $(seq 1 90); do
  state=$(curl -fsS "http://localhost:8000/api/deliveries/$delivery_id")
  segment_two=$(printf "%s" "$state" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["segments"][1]["status"])')
  custodian=$(curl -fsS http://localhost:8000/api/packages/package_1/custody |
    python3 -c 'import json,sys; d=json.load(sys.stdin); print(d[-1]["new_custodian"] if d else "")')
  if [ "$segment_two" = "RUNNING" ] && [ "$custodian" = "corridor_robot_1" ]; then
    echo "Injecting corridor_robot_1 disconnect after custody commit"
    curl -fsS -X POST http://localhost:8000/api/robots/corridor_robot_1/disconnect >/dev/null
    break
  fi
  sleep 1
done

for _ in $(seq 1 120); do
  state=$(curl -fsS "http://localhost:8000/api/deliveries/$delivery_id")
  delivery_state=$(printf "%s" "$state" | python3 -c 'import json,sys; print(json.load(sys.stdin)["status"])')
  echo "Delivery status: $delivery_state"
  if [ "$delivery_state" = "COMPLETED" ] || [ "$delivery_state" = "FAILED" ]; then
    break
  fi
  sleep 2
done

echo "Final custody chain:"
curl -fsS http://localhost:8000/api/packages/package_1/custody | python3 -m json.tool

curl -fsS -X POST http://localhost:8000/api/robots/corridor_robot_1/reconnect >/dev/null
echo "Recovery robot restored for the next demo."
