export type Robot = {
  id: string;
  zone: string;
  capabilities: string[];
  position: { x: number; y: number };
  battery: number;
  connection_state: string;
  operating_state: string;
  active_mission_id: string | null;
};

export type Segment = {
  id: string;
  sequence_number: number;
  source_waypoint: string;
  destination_waypoint: string;
  assigned_robot_id: string | null;
  assignment_score: Record<string, number> | null;
  status: string;
};

export type Delivery = {
  id: string;
  package_id: string;
  status: string;
  segments?: Segment[];
  handoffs?: Array<{ id: string; station_id: string; state: string }>;
};

export type Event = {
  id: string;
  event_type: string;
  entity_type: string;
  entity_id: string;
  payload: Record<string, unknown>;
  timestamp: string;
};

