# Architecture

FleetRelay separates planning from execution:

- The orchestrator owns deliveries, capability matching, mission progression, custody,
  and recovery.
- PostgreSQL is the authoritative state store.
- MQTT carries orders and robot status.
- Robot simulators own local motion and action execution.
- The dashboard is operationally read-oriented and issues explicit demo controls.

The split mirrors Mission Control's orchestration role, Mission Dispatch's
cloud-to-robot communication role, and Cloud Control's robot-side execution role.

Critical handoff state is committed in a database transaction. Telemetry is
reconstructable and may be duplicated, while custody changes must be idempotent.

