import React, { useEffect, useState, useCallback } from 'react';
import { api, WorkItemDetail, Signal } from '../api';
import { Page } from '../App';

interface Props { id: string; navigate: (p: Page) => void; }

interface Toast { msg: string; type: 'success' | 'error'; }

const ROOT_CAUSE_OPTIONS = [
  'INFRASTRUCTURE','APPLICATION','DATABASE',
  'NETWORK','CONFIGURATION','THIRD_PARTY','UNKNOWN',
];

const STATUS_FLOW = ['OPEN','INVESTIGATING','RESOLVED','CLOSED'];

function fmt(iso: string | null): string {
  if (!iso) return '—';
  return new Date(iso).toLocaleString();
}

function toInputDatetime(iso: string): string {
  return iso ? iso.slice(0, 16) : '';
}

const IncidentDetail: React.FC<Props> = ({ id, navigate }) => {
  const [item, setItem]         = useState<WorkItemDetail | null>(null);
  const [loading, setLoading]   = useState(true);
  const [toast, setToast]       = useState<Toast | null>(null);
  const [showRCA, setShowRCA]   = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const [rca, setRca] = useState({
    root_cause_category: 'INFRASTRUCTURE',
    timeline: '',
    fix_applied: '',
    prevention_steps: '',
    incident_start: '',
    incident_end: '',
    submitted_by: '',
  });

  const load = useCallback(async () => {
    try {
      const d = await api.getWorkItem(id);
      setItem(d);
      if (d.start_time && !rca.incident_start) {
        setRca(r => ({ ...r, incident_start: toInputDatetime(d.start_time) }));
      }
    } catch (e: any) {
      showToast(e.message, 'error');
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => { load(); }, [load]);

  const showToast = (msg: string, type: 'success' | 'error') => {
    setToast({ msg, type });
    setTimeout(() => setToast(null), 3500);
  };

  const transition = async (newStatus: string) => {
    try {
      await api.updateStatus(id, newStatus);
      showToast(`Status updated to ${newStatus}`, 'success');
      load();
    } catch (e: any) {
      showToast(e.message, 'error');
    }
  };

  const submitRCA = async () => {
    if (!rca.timeline.trim() || !rca.fix_applied.trim() || !rca.prevention_steps.trim()) {
      showToast('All RCA fields are required', 'error');
      return;
    }
    if (!rca.incident_start || !rca.incident_end) {
      showToast('Incident start and end times are required', 'error');
      return;
    }
    setSubmitting(true);
    try {
      await api.submitRCA(id, {
        ...rca,
        incident_start: new Date(rca.incident_start).toISOString(),
        incident_end:   new Date(rca.incident_end).toISOString(),
      });
      showToast('RCA submitted successfully', 'success');
      setShowRCA(false);
      load();
    } catch (e: any) {
      showToast(e.message, 'error');
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) return <div className="loading-bar" />;
  if (!item)   return <div className="error-msg">Incident not found</div>;

  const hasRCA   = item.rca != null;
  const canClose = item.status === 'RESOLVED' && hasRCA;

  return (
    <div className="detail-page">
      <button className="back-btn" onClick={() => navigate({ name: 'dashboard' })}>
        ← BACK TO DASHBOARD
      </button>

      <div className="detail-header">
        <div style={{ display: 'flex', gap: 10, alignItems: 'center', marginBottom: 8 }}>
          <span className={`badge badge-${item.priority.toLowerCase()}`}>{item.priority}</span>
          <span className={`badge badge-${item.status.toLowerCase()}`}>{item.status}</span>
          {item.mttr_minutes != null && (
            <span style={{ fontSize: 11, color: 'var(--text-3)', marginLeft: 8 }}>
              MTTR: <span style={{ color: 'var(--accent)' }}>{item.mttr_minutes.toFixed(1)} min</span>
            </span>
          )}
        </div>
        <div className="detail-title">{item.title}</div>
        <div className="detail-meta">
          <span className="meta-item"><span className="meta-label">COMPONENT </span>{item.component_id}</span>
          <span className="meta-item"><span className="meta-label">SIGNALS </span>{item.signal_count}</span>
          <span className="meta-item"><span className="meta-label">STARTED </span>{fmt(item.start_time)}</span>
          {item.end_time && <span className="meta-item"><span className="meta-label">ENDED </span>{fmt(item.end_time)}</span>}
        </div>
        {item.description && (
          <div style={{ fontSize: 12, color: 'var(--text-2)', lineHeight: 1.7 }}>{item.description}</div>
        )}
      </div>

      <div className="transition-panel">
        <div className="panel-title">STATE MACHINE — WORK ITEM LIFECYCLE</div>
        <div className="transition-flow">
          {STATUS_FLOW.map((s, i) => (
            <React.Fragment key={s}>
              <div className={`flow-step ${item.status === s ? 'current' : ''}`}>{s}</div>
              {i < STATUS_FLOW.length - 1 && <div className="flow-arrow">→</div>}
            </React.Fragment>
          ))}
        </div>
        <div className="transition-btns">
          {item.status === 'OPEN' && (
            <button className="btn btn-investigating" onClick={() => transition('INVESTIGATING')}>
              → START INVESTIGATING
            </button>
          )}
          {item.status === 'INVESTIGATING' && (
            <button className="btn btn-resolved" onClick={() => transition('RESOLVED')}>
              → MARK RESOLVED
            </button>
          )}
          {item.status === 'RESOLVED' && (
            <>
              {!hasRCA && (
                <button className="btn btn-primary" onClick={() => setShowRCA(true)}>
                  + SUBMIT RCA FIRST
                </button>
              )}
              <button
                className="btn btn-closed"
                onClick={() => transition('CLOSED')}
                disabled={!canClose}
                title={!canClose ? 'RCA required before closing' : ''}
              >
                → CLOSE INCIDENT {!canClose && '(RCA required)'}
              </button>
            </>
          )}
          {item.status === 'CLOSED' && (
            <span style={{ color: 'var(--text-3)', fontSize: 11, letterSpacing: 1 }}>
              ✓ INCIDENT CLOSED
            </span>
          )}
        </div>
      </div>

      {hasRCA ? (
        <div className="rca-panel">
          <div className="panel-title">ROOT CAUSE ANALYSIS</div>
          <div className="form-grid">
            <div className="form-group">
              <div className="form-label">ROOT CAUSE CATEGORY</div>
              <div style={{ color: 'var(--accent)', fontSize: 12 }}>{item.rca!.root_cause_category}</div>
            </div>
            <div className="form-group">
              <div className="form-label">MTTR</div>
              <div className="mttr-value">{item.rca!.mttr_minutes?.toFixed(1) ?? '—'} <span style={{ fontSize: 14 }}>min</span></div>
            </div>
            <div className="form-group full">
              <div className="form-label">TIMELINE</div>
              <div style={{ fontSize: 12, color: 'var(--text-2)', whiteSpace: 'pre-wrap' }}>{item.rca!.timeline}</div>
            </div>
            <div className="form-group">
              <div className="form-label">FIX APPLIED</div>
              <div style={{ fontSize: 12, color: 'var(--text-2)' }}>{item.rca!.fix_applied}</div>
            </div>
            <div className="form-group">
              <div className="form-label">PREVENTION STEPS</div>
              <div style={{ fontSize: 12, color: 'var(--text-2)' }}>{item.rca!.prevention_steps}</div>
            </div>
          </div>
        </div>
      ) : (item.status === 'RESOLVED' || showRCA) ? (
        <div className="rca-panel">
          <div className="panel-title">SUBMIT ROOT CAUSE ANALYSIS</div>
          <div className="form-grid">
            <div className="form-group">
              <label className="form-label">ROOT CAUSE CATEGORY</label>
              <select
                className="form-select"
                value={rca.root_cause_category}
                onChange={e => setRca(r => ({ ...r, root_cause_category: e.target.value }))}
              >
                {ROOT_CAUSE_OPTIONS.map(o => <option key={o} value={o}>{o}</option>)}
              </select>
            </div>
            <div className="form-group">
              <label className="form-label">SUBMITTED BY</label>
              <input
                className="form-input"
                placeholder="engineer name (optional)"
                value={rca.submitted_by}
                onChange={e => setRca(r => ({ ...r, submitted_by: e.target.value }))}
              />
            </div>
            <div className="form-group">
              <label className="form-label">INCIDENT START</label>
              <input
                type="datetime-local"
                className="form-input"
                value={rca.incident_start}
                onChange={e => setRca(r => ({ ...r, incident_start: e.target.value }))}
              />
            </div>
            <div className="form-group">
              <label className="form-label">INCIDENT END</label>
              <input
                type="datetime-local"
                className="form-input"
                value={rca.incident_end}
                onChange={e => setRca(r => ({ ...r, incident_end: e.target.value }))}
              />
            </div>
            <div className="form-group full">
              <label className="form-label">TIMELINE</label>
              <textarea
                className="form-textarea"
                placeholder="14:02 — Alert fired&#10;14:05 — Engineer paged&#10;14:12 — Root cause identified..."
                value={rca.timeline}
                onChange={e => setRca(r => ({ ...r, timeline: e.target.value }))}
                style={{ minHeight: 100 }}
              />
            </div>
            <div className="form-group full">
              <label className="form-label">FIX APPLIED</label>
              <textarea
                className="form-textarea"
                placeholder="Describe exactly what was done to resolve the incident..."
                value={rca.fix_applied}
                onChange={e => setRca(r => ({ ...r, fix_applied: e.target.value }))}
              />
            </div>
            <div className="form-group full">
              <label className="form-label">PREVENTION STEPS</label>
              <textarea
                className="form-textarea"
                placeholder="What will prevent this from happening again?..."
                value={rca.prevention_steps}
                onChange={e => setRca(r => ({ ...r, prevention_steps: e.target.value }))}
              />
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <button className="btn btn-primary" onClick={submitRCA} disabled={submitting}>
              {submitting ? 'SUBMITTING...' : '✓ SUBMIT RCA'}
            </button>
            <button className="btn btn-secondary" onClick={() => setShowRCA(false)}>CANCEL</button>
          </div>
        </div>
      ) : (
        <div className="rca-panel" style={{ textAlign: 'center', padding: 32 }}>
          <div style={{ color: 'var(--text-3)', fontSize: 11, letterSpacing: 2 }}>
            RCA CAN BE SUBMITTED AFTER INCIDENT IS RESOLVED
          </div>
        </div>
      )}

      <div className="signals-panel">
        <div className="panel-title" style={{ marginBottom: 14 }}>
          RAW SIGNALS — {item.signals.length} SHOWN
        </div>
        {item.signals.length === 0 ? (
          <div style={{ color: 'var(--text-3)', fontSize: 11, textAlign: 'center', padding: 20 }}>
            NO SIGNALS YET
          </div>
        ) : (
          item.signals.map((s: Signal, i: number) => (
            <div key={s.id || i} className="signal-item">
              <div className="signal-header">
                <span className="signal-error">{s.error_type}</span>
                <span className="signal-time">{fmt(s.timestamp)}</span>
              </div>
              <div className="signal-msg">{s.message}</div>
            </div>
          ))
        )}
      </div>

      {toast && <div className={`toast ${toast.type}`}>{toast.msg}</div>}
    </div>
  );
};

export default IncidentDetail;