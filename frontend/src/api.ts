const BASE = 'http://localhost:8000';

export interface WorkItem {
  id: string;
  component_id: string;
  title: string;
  description: string | null;
  priority: 'P0' | 'P1' | 'P2' | 'P3';
  status: 'OPEN' | 'INVESTIGATING' | 'RESOLVED' | 'CLOSED';
  start_time: string;
  end_time: string | null;
  created_at: string;
  updated_at: string;
  mttr_minutes: number | null;
  signal_count: string;
  rca: RCA | null;
}

export interface RCA {
  id: string;
  work_item_id: string;
  root_cause_category: string;
  timeline: string;
  fix_applied: string;
  prevention_steps: string;
  incident_start: string;
  incident_end: string;
  mttr_minutes: number | null;
  submitted_at: string;
  submitted_by: string | null;
}

export interface Signal {
  id: string;
  component_id: string;
  component_type: string;
  severity: string;
  error_type: string;
  message: string;
  work_item_id: string | null;
  timestamp: string;
  host: string | null;
  region: string | null;
}

export interface DashboardStats {
  total_open: number;
  total_investigating: number;
  total_resolved: number;
  total_closed: number;
  p0_count: number;
  p1_count: number;
  p2_count: number;
  avg_mttr_minutes: number | null;
  signals_per_sec: number;
  last_updated: string | null;
}

export interface DashboardResponse {
  stats: DashboardStats;
  incidents: WorkItem[];
}

export interface WorkItemDetail extends WorkItem {
  signals: Signal[];
}

async function req<T>(path: string, opts?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...opts,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(typeof err.detail === 'string' ? err.detail : JSON.stringify(err.detail));
  }
  return res.json();
}

export const api = {
  getDashboard: () => req<DashboardResponse>('/dashboard'),
  getWorkItems: () => req<WorkItem[]>('/work-items'),
  getWorkItem:  (id: string) => req<WorkItemDetail>(`/work-items/${id}`),
  updateStatus: (id: string, status: string) =>
    req<WorkItem>(`/work-items/${id}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    }),
  submitRCA: (id: string, body: object) =>
    req<RCA>(`/work-items/${id}/rca`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  ingestSignal: (body: object) =>
    req('/signals', { method: 'POST', body: JSON.stringify(body) }),
};