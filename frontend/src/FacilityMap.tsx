import type { Robot } from "./types";

const points: Record<string, [number, number]> = {
  storage_shelf_1: [80, 180],
  storage_entry: [220, 180],
  handoff_a: [330, 180],
  corridor_mid: [500, 180],
  handoff_b: [670, 180],
  secure_entry: [760, 180],
  secure_room_1: [900, 180]
};

const colors: Record<string, string> = {
  storage: "#76b900",
  corridor: "#54a7ff",
  secure: "#b58cff"
};

export function FacilityMap({ robots }: { robots: Robot[] }) {
  return (
    <svg className="facility" viewBox="0 0 980 360" role="img" aria-label="Fleet facility map">
      <defs>
        <filter id="glow"><feGaussianBlur stdDeviation="3" result="blur" /></filter>
      </defs>
      <rect x="22" y="50" width="320" height="260" rx="20" className="zone storage-zone" />
      <rect x="350" y="50" width="310" height="260" rx="20" className="zone corridor-zone" />
      <rect x="668" y="50" width="290" height="260" rx="20" className="zone secure-zone" />
      <text x="46" y="84" className="zone-label">STORAGE</text>
      <text x="374" y="84" className="zone-label">PUBLIC CORRIDOR</text>
      <text x="692" y="84" className="zone-label">SECURE</text>
      <polyline
        points={Object.values(points).map(([x, y]) => `${x},${y}`).join(" ")}
        className="route"
      />
      {Object.entries(points).map(([name, [x, y]]) => (
        <g key={name}>
          <circle cx={x} cy={y} r={name.startsWith("handoff") ? 12 : 7} className="waypoint" />
          <text x={x} y={y + 34} textAnchor="middle" className="point-label">{name}</text>
        </g>
      ))}
      {robots.map((robot) => (
        <g
          key={robot.id}
          className={`robot-marker ${robot.connection_state === "OFFLINE" ? "offline" : ""}`}
          style={{ transform: `translate(${robot.position.x}px, ${robot.position.y}px)` }}
        >
          <circle r="18" fill={colors[robot.zone]} opacity=".25" filter="url(#glow)" />
          <rect x="-13" y="-11" width="26" height="22" rx="6" fill={colors[robot.zone]} />
          <circle cx="-7" cy="13" r="3" />
          <circle cx="7" cy="13" r="3" />
          <text y="-25" textAnchor="middle" className="robot-label">{robot.id}</text>
        </g>
      ))}
    </svg>
  );
}

