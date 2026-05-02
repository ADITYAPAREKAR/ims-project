import React, { useEffect, useState, useCallback } from 'react';
import { api, DashboardResponse, WorkItem } from '../api';
import { Page } from '../App';

interface Props { navigate: (p: Page) => void; }

const priorityClass = (p: string) => p.toLowerCase();
const statusClass   = (s: string) => s.toLowerCase();

function timeAgo(iso: string): string {
  const diff = Date.now() - new Date(iso).getTime();
  const m = Math.floor(diff / 60000);
  if (m < 1)  return 'just now';
  if (m < 60) return `${m}m ago`;
  const h = Math.floor(m / 60);
  if (h < 24) return `${h}h ago`;
  return `${Math.floor(h / 24)}d ago`;
}

const Dashboard: React.FC<Props> = ({ navigate }) => {
  const [data, setData]       = useState<DashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError]     = useState('');
  const [filter, setFilter]   = useState<string>('ALL');

  const load = useCallback(async () => {
    try {
      const d = await api.getDashboard();
      setData(d);
      setError('');
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    const iv = setInterval(load, 8000);
    return () => clearInterval(iv);
  }, [load]);

  const incidents: WorkItem[] = data?.incidents ?? [];
  const stats = data?.stats;

  const filtered = filter === 'ALL'
    ? incidents
    : incidents.filter(i => i.priority === filter || i.status === filter);

  return (
    <div>
      {loading && <div className="loading-bar" />}

      <div className="stats-grid">
        <div className="stat-card p0">
          <div className="stat-label">P0 CRITICAL</div>
          <div className="stat-value">{stats?.p0_count ?? 0}</div>
          <div className="stat-sub">active incidents</div>
        </div>
        <div className="stat-card p1">
          <div className="stat-label">P1 HIGH</div>
          <div className="stat-value">{stats?.p1_count ?? 0}</div>
          <div className="stat-sub">active incidents</div>
        </div>
        <div className="stat-card p2">
          <div className="stat-label">P2 MEDIUM</div>
          <div className="stat-value">{stats?.p2_count ?? 0}</div>
          <div className="stat-sub">active incidents</div>
        </div>
        <div className="stat-card info">
          <div className="stat-label">OPEN</div>
          <div className="stat-value">{stats?.total_open ?? 0}</div>
          <div className="stat-sub">needs attention</div>
        </div>
        <div className="stat-card neutral">
          <div className="stat-label">INVESTIGATING</div>
          <div className="stat-value">{stats?.total_investigating ?? 0}</div>
          <div className="stat-sub">in progress</div>
        </div>
        <div className="stat-card p3">
          <div className="stat-label">RESOLVED</div>
          <div className="stat-value">{stats?.total_resolved ?? 0}</div>
          <div className="stat-sub">pending close</div>
        </div>
        <div className="stat-card info">
          <div className="stat-label">SIGNALS/SEC</div>
          <div className="stat-value">{stats?.signals_per_sec?.toFixed(1) ?? '0.0'}</div>
          <div className="stat-sub">ingestion rate</div>
        </div>
      </div>

      <div className="section-header">
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
          <span className="section-title" style={{ alignSelf: 'center', marginRight: 8 }}>ACTIVE INCIDENTS</span>
          {['ALL','P0','P1','P2','P3','OPEN','INVESTIGATING','RESOLVED'].map(f => (
            <button
              key={f}
              className={`nav-btn ${filter === f ? 'active' : ''}`}
              onClick={() => setFilter(f)}
              style={{ fontSize: 10, padding: '4px 10px' }}
            >
              {f}
            </button>
          ))}
        </div>
        <button className="refresh-btn" onClick={load}>↺ REFRESH</button>
      </div>

      <div className="incident-table">
        <div className="table-head">
          <div className="th">PRIORITY</div>
          <div className="th">INCIDENT</div>
          <div className="th">STATUS</div>
          <div className="th">COMPONENT</div>
          <div className="th">SIGNALS</div>
          <div className="th">AGE</div>
        </div>

        {error && <div className="error-msg">⚠ {error}</div>}

        {!error && filtered.length === 0 && (
          <div className="empty-state">
            {loading ? 'LOADING...' : 'NO ACTIVE INCIDENTS'}
          </div>
        )}

        {filtered.map((inc, i) => (
          <div
            key={inc.id}
            className={`incident-row ${priorityClass(inc.priority)}`}
            onClick={() => navigate({ name: 'detail', id: inc.id })}
            style={{ animationDelay: `${i * 40}ms` }}
          >
            <div>
              <span className={`badge badge-${priorityClass(inc.priority)}`}>
                {inc.priority}
              </span>
            </div>
            <div>
              <div className="incident-title">{inc.title}</div>
              <div className="incident-comp">{inc.component_id}</div>
            </div>
            <div>
              <span className={`badge badge-${statusClass(inc.status)}`}>
                {inc.status}
              </span>
            </div>
            <div className="time-text">{inc.component_id}</div>
            <div className="signal-count">{inc.signal_count}</div>
            <div className="time-text">{timeAgo(inc.created_at)}</div>
          </div>
        ))}
      </div>
    </div>
  );
};

export default Dashboard;