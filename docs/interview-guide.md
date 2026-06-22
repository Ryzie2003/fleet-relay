# Interview guide

## Two-minute explanation

Different robots have different zone permissions, so no single robot can complete the
delivery. FleetRelay decomposes one package delivery into three linked missions,
filters robots by zone and capability, and chooses an available robot with a simple
explainable score. Orders travel over MQTT using VDA5050-shaped messages. At zone
boundaries, sender and receiver acknowledgments form a two-party handoff. Package
custody changes only after both acknowledgments, using an idempotent database commit.
If a robot disconnects, FleetRelay preserves committed custody and reassigns only the
unfinished segment.

## Why this requires a fleet

The storage, public corridor, and secure zones impose different capabilities and
permissions. The service composes those constrained robots into a delivery capability
none has independently.

## Why MQTT and VDA5050

MQTT tolerates intermittent clients and has low protocol overhead. VDA5050 supplies a
shared order/state vocabulary between fleet services and heterogeneous mobile robots.
The demo uses a documented subset rather than claiming complete compliance.

## Likely questions

### How do you handle duplicate messages?

Robot order IDs are stable, simulators ignore duplicate active orders, and custody
commits use a unique idempotency key. Telemetry may repeat without changing durable
ownership.

### Why not use a distributed transaction between robots?

Robots acknowledge observations; the cloud database owns the authoritative custody
transition. This keeps the critical transaction inside one consistency boundary.

### What happens if the receiver disconnects after accepting?

If the handoff is not committed, the sender remains custodian. If it is committed, the
ledger remains unchanged and recovery begins at the committed station.

### Why is the assignment algorithm simple?

The goal is explainability and deterministic recovery. Capability filtering removes
invalid choices; distance, utilization, and battery capture the relevant demo costs.
An optimizer could replace the scorer behind the same interface.

### What belongs on the cloud versus robot?

The cloud owns delivery intent, assignment, cross-robot coordination, and durable
custody. The robot owns local motion, action execution, and current telemetry.

