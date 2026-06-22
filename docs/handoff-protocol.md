# Handoff protocol

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> OFFERED: sender acknowledgment
    PENDING --> ACCEPTED: receiver arrives first
    OFFERED --> ACCEPTED: receiver acknowledgment
    ACCEPTED --> COMMITTED: both acknowledgments present
    PENDING --> EXPIRED
    OFFERED --> EXPIRED
    ACCEPTED --> FAILED
    PENDING --> CANCELLED
```

Custody changes only at `COMMITTED`. The commit:

1. Loads the package and handoff.
2. Checks the unique idempotency key `handoff:{id}:commit`.
3. Updates the package custodian and waypoint.
4. Appends a custody event.
5. Marks the handoff committed.

The unique key makes duplicate MQTT acknowledgments harmless.

