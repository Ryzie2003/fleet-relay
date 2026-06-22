import { useCallback, useEffect, useState } from "react";
import { get, post } from "./api";
import { FacilityMap } from "./FacilityMap";
import type { Delivery, Event, Robot } from "./types";

function Status({ value }: { value: string }) {
  return <span className={`status ${value.toLowerCase()}`}>{value}</span>;
}

export default function App() {
  const [robots, setRobots] = useState<Robot[]>([]);
  const [delivery, setDelivery] = useState<Delivery | null>(null);
  const [events, setEvents] = useState<Event[]>([]);
  const [custody, setCustody] = useState<Array<Record<string, string>>>([]);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [robotData, deliveryList, eventData, custodyData] = await Promise.all([
        get<Robot[]>("/api/robots"),
        get<Delivery[]>("/api/deliveries"),
        get<Event[]>("/api/system/events"),
        get<Array<Record<string, string>>>("/api/packages/package_1/custody")
      ]);
      setRobots(robotData);
      setEvents(eventData);
      setCustody(custodyData);
      if (deliveryList[0]) {
        setDelivery(await get<Delivery>(`/api/deliveries/${deliveryList[0].id}`));
      } else {
        setDelivery(null);
      }
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to reach orchestrator");
    }
  }, []);

  useEffect(() => {
    refresh();
    const interval = window.setInterval(refresh, 1000);
    return () => window.clearInterval(interval);
  }, [refresh]);

  async function action(path: string) {
    try {
      await post(path);
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Action failed");
    }
  }

  return (
    <main>
      <header>
        <div>
          <p className="eyebrow">CLOUD ROBOTICS / OPERATIONS</p>
          <h1>Fleet<span>Relay</span></h1>
          <p className="subtitle">Capability-aware delivery across heterogeneous robot zones.</p>
        </div>
        <div className="controls">
          <button onClick={() => action("/api/demo/start")} disabled={delivery?.status === "RUNNING"}>
            Start delivery
          </button>
          <button className="secondary" onClick={() => action("/api/demo/reset")}>Reset</button>
        </div>
      </header>
      {error && <div className="error">{error}</div>}

      <section className="map-card">
        <div className="section-heading">
          <div><p className="eyebrow">LIVE FACILITY</p><h2>Package route</h2></div>
          <Status value={delivery?.status ?? "READY"} />
        </div>
        <FacilityMap robots={robots} />
      </section>

      <section className="grid">
        <article className="panel robots-panel">
          <div className="section-heading"><h2>Fleet</h2><span>{robots.length} robots</span></div>
          <div className="robot-list">
            {robots.map((robot) => (
              <div className="robot-card" key={robot.id}>
                <div>
                  <strong>{robot.id}</strong>
                  <small>{robot.zone} · {robot.capabilities.join(" / ")}</small>
                </div>
                <div className="robot-meta">
                  <Status value={robot.connection_state} />
                  <span>{Math.round(robot.battery)}%</span>
                  {robot.id === "corridor_robot_1" && (
                    <button className="danger tiny" onClick={() => action(`/api/robots/${robot.id}/disconnect`)}>
                      Disconnect
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </article>

        <article className="panel">
          <div className="section-heading"><h2>Delivery segments</h2><span>{delivery?.package_id ?? "No package"}</span></div>
          <div className="timeline">
            {delivery?.segments?.map((segment) => (
              <div className="timeline-item" key={segment.id}>
                <div className="step">{segment.sequence_number}</div>
                <div>
                  <strong>{segment.source_waypoint} → {segment.destination_waypoint}</strong>
                  <small>{segment.assigned_robot_id ?? "Unassigned"}</small>
                  {segment.assignment_score && (
                    <small className="score">score {segment.assignment_score.total.toFixed(0)} = distance {segment.assignment_score.distance.toFixed(0)} + penalties</small>
                  )}
                </div>
                <Status value={segment.status} />
              </div>
            )) ?? <p className="empty">Start a delivery to create the mission chain.</p>}
          </div>
        </article>

        <article className="panel">
          <div className="section-heading"><h2>Custody ledger</h2><span>append-only</span></div>
          <div className="ledger">
            {custody.map((item) => (
              <div key={item.id}>
                <span className="ledger-dot" />
                <div><strong>{item.event_type}</strong><small>{item.previous_custodian ?? "facility"} → {item.new_custodian ?? "recipient"}</small></div>
              </div>
            ))}
            {!custody.length && <p className="empty">Custody events will appear here.</p>}
          </div>
        </article>

        <article className="panel">
          <div className="section-heading"><h2>System events</h2><span>latest 100</span></div>
          <div className="events">
            {events.slice(0, 10).map((event) => (
              <div key={event.id}>
                <time>{new Date(event.timestamp).toLocaleTimeString()}</time>
                <strong>{event.event_type.replaceAll("_", " ")}</strong>
                <small>{event.entity_type} · {event.entity_id.slice(0, 8)}</small>
              </div>
            ))}
          </div>
        </article>
      </section>
    </main>
  );
}

