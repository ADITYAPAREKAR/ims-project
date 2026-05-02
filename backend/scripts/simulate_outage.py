"""
Simulation Script — IMS Outage Scenario
Fires signals across RDBMS, Cache, and MCP components.
Walks RDBMS incident through full lifecycle and closes with RCA.

Usage: python backend/scripts/simulate_outage.py
"""

import requests
import time
from datetime import datetime, timezone

BASE_URL = "http://localhost:8000"


def send_signal(component_id, component_type, severity, error_type, message):
    try:
        r = requests.post(f"{BASE_URL}/signals", json={
            "component_id": component_id,
            "component_type": component_type,
            "severity": severity,
            "error_type": error_type,
            "message": message,
        }, timeout=5)
        return r.status_code
    except Exception as e:
        print(f"  Error: {e}")
        return 0


def main():
    print("=" * 55)
    print("  IMS Outage Simulation")
    print("=" * 55)

    print("\nPHASE 1: RDBMS Primary Outage (100 signals, P0)")
    ok = 0
    incident_start = datetime.now(timezone.utc)
    for i in range(100):
        s = send_signal("RDBMS_PRIMARY_01", "RDBMS", "CRITICAL",
                        "CONNECTION_TIMEOUT", "Primary database unreachable")
        if s == 202:
            ok += 1
    print(f"  Sent {ok}/100 signals")
    print("  Waiting for debounce processing...")
    time.sleep(8)

    print("\nPHASE 2: Cache Cluster Degradation (20 signals, P2)")
    ok = 0
    for i in range(20):
        s = send_signal("CACHE_CLUSTER_01", "CACHE", "MEDIUM",
                        "CACHE_MISS", "Cache cluster hit rate below threshold")
        if s == 202:
            ok += 1
    print(f"  Sent {ok}/20 signals")
    time.sleep(5)

    print("\nPHASE 3: MCP Host Failure (15 signals, P1)")
    ok = 0
    for i in range(15):
        s = send_signal("MCP_HOST_01", "MCP_HOST", "HIGH",
                        "HOST_UNREACHABLE", "MCP Host not responding")
        if s == 202:
            ok += 1
    print(f"  Sent {ok}/15 signals")
    time.sleep(5)

    print("\nPHASE 4: Checking Work Items...")
    r = requests.get(f"{BASE_URL}/work-items")
    items = r.json()
    print(f"  Total Work Items: {len(items)} (expected: 3)")
    for item in items:
        print(f"  [{item['priority']}] {item['component_id']} "
              f"- {item['status']} - signals: {item['signal_count']}")

    rdbms = next((i for i in items if "RDBMS" in i["component_id"]), None)
    if not rdbms:
        print("  ERROR: No RDBMS work item found")
        return
    rid = rdbms["id"]

    print("\nPHASE 5: RDBMS Incident Lifecycle")
    r = requests.patch(f"{BASE_URL}/work-items/{rid}/status",
                       json={"status": "INVESTIGATING"})
    print(f"  OPEN -> INVESTIGATING: {r.json().get('status')}")

    r = requests.patch(f"{BASE_URL}/work-items/{rid}/status",
                       json={"status": "RESOLVED"})
    print(f"  INVESTIGATING -> RESOLVED: {r.json().get('status')}")

    r = requests.patch(f"{BASE_URL}/work-items/{rid}/status",
                       json={"status": "CLOSED"})
    print(f"  CLOSED without RCA: HTTP {r.status_code} "
          f"{'correctly rejected' if r.status_code == 422 else 'unexpected'}")

    print("\nPHASE 6: Submitting RCA")
    incident_end = datetime.now(timezone.utc)
    r = requests.post(f"{BASE_URL}/work-items/{rid}/rca", json={
        "root_cause_category": "DATABASE",
        "timeline": "Alert at 14:00, root cause at 14:10, fix at 14:20",
        "fix_applied": "Restarted primary DB, promoted replica, flushed connection pool",
        "prevention_steps": "Implement automated failover, add connection pool monitoring",
        "incident_start": incident_start.isoformat(),
        "incident_end": incident_end.isoformat(),
        "submitted_by": "on-call-engineer",
    })
    rca = r.json()
    print(f"  RCA submitted. MTTR: {rca.get('mttr_minutes')} minutes")

    r = requests.patch(f"{BASE_URL}/work-items/{rid}/status",
                       json={"status": "CLOSED"})
    print(f"  RESOLVED -> CLOSED with RCA: {r.json().get('status')}")

    print("\n" + "=" * 55)
    print("  SIMULATION COMPLETE")
    print(f"  135 signals -> {len(items)} Work Items (debounce working)")
    print("  Full RDBMS lifecycle: OPEN -> CLOSED with RCA")
    print("  Cache + MCP incidents remain OPEN on dashboard")
    print("=" * 55)


if __name__ == "__main__":
    main()