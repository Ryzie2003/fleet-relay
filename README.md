# FleetRelay

FleetRelay is a CPU-only cloud robotics demonstration that coordinates one package
across robots with different zone permissions. It decomposes a delivery into linked
missions, assigns each mission by capability, and records package custody through
failure-safe handoffs.

The project is designed as a concise demonstration of the architectural ideas behind
NVIDIA Isaac Mission Control, Mission Dispatch, Isaac ROS Cloud Control, MQTT, and
VDA5050. It does not claim full VDA5050 compliance or production readiness.

## Demo

```bash
make demo
```

Open:

- Dashboard: http://localhost:8080
- OpenAPI: http://localhost:8000/docs

Select **Start delivery** to move `package_1` from storage to a secure room. During
the corridor segment, select **Disconnect** on `corridor_robot_1`. The orchestrator
will keep the custody ledger intact and reassign unfinished work to
`corridor_robot_2`.

For a scripted failure demonstration:

```bash
make demo-script
```

## Architecture

```mermaid
flowchart LR
    UI[React operations dashboard] <-- REST / polling --> O[FastAPI orchestrator]
    O <--> DB[(PostgreSQL)]
    O -- VDA5050-shaped orders --> M[(Mosquitto MQTT)]
    M <--> S[Storage robot simulator]
    M <--> C1[Corridor robot 1]
    M <--> C2[Corridor recovery robot]
    M <--> R[Secure robot simulator]
    O -. optional REST adapters .-> MC[Isaac Mission Control]
    O -. optional REST adapters .-> MD[Isaac Mission Dispatch]
```

## Delivery model

```mermaid
sequenceDiagram
    participant S as Storage robot
    participant O as FleetRelay
    participant C as Corridor robot
    participant R as Secure robot
    S->>O: pickup and offerHandoff complete
    O->>C: assign corridor segment
    C->>O: acceptHandoff
    O->>O: transactional custody commit
    C->>O: offerHandoff at B
    O->>R: assign secure segment
    R->>O: acceptHandoff and secureDelivery
```

Each assignment is explainable:

```text
score = distance to segment start
      + active mission penalty
      + low battery penalty
```

Eligibility is checked first using zone, capabilities, connection, availability,
and minimum battery.

## Repository layout

```text
backend/     FastAPI, SQLAlchemy domain model, MQTT gateway, NVIDIA adapters
simulator/   Config-driven VDA5050-shaped MQTT robot clients
frontend/    React/TypeScript 2D operations dashboard
docs/        Protocol, recovery, architecture, and interview notes
scripts/     Repeatable demo and reset automation
```

## Development

Backend:

```bash
cd backend
python -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
pytest
ruff check src tests
mypy src
```

Frontend:

```bash
cd frontend
npm install
npm test
npm run build
```

Full image build:

```bash
docker compose build
```

## Optional NVIDIA integration

`backend/src/fleetrelay/integrations/nvidia.py` provides configurable Mission Control
and Mission Dispatch REST adapters. The normal demo publishes directly to MQTT so it
does not require NGC access or NVIDIA containers.

To point the orchestrator at locally running NVIDIA services:

```bash
docker compose -f docker-compose.yml -f docker-compose.nvidia.yml up --build
```

The standalone adapter is the implemented demo execution path. The NVIDIA adapters
are integration boundaries and require endpoint/payload adjustment for the exact
release being used.

## Known limitations

- The facility and route graph are deliberately fixed.
- Robot motion is kinematic 2D interpolation, not physics simulation.
- MQTT is anonymous in local Compose.
- Recovery supports the three bounded scenarios documented in
  [failure-recovery.md](docs/failure-recovery.md).
- Authentication, traffic conflict avoidance, charger scheduling, and production
  observability are outside the demonstration scope.

## Résumé bullets

- Built a capability-aware cloud orchestration service that decomposes cross-zone
  deliveries into coordinated robot missions using MQTT and VDA5050-inspired messages.
- Designed an idempotent two-party handoff protocol and append-only custody ledger,
  allowing failed robot work to be reassigned without replaying completed segments.
- Developed a CPU-only multi-robot simulator and real-time React dashboard for mission,
  battery, custody, and recovery visualization.

