import pytest
from datetime import datetime
import uuid
from unittest.mock import AsyncMock, patch

from app.models.work_item import RCA, WorkItemStatus, Priority, RootCauseCategory
from app.services.state_machine import validate_transition
from app.services.alert_strategy import AlertStrategySelector
from app.models.signal import ComponentType


class TestRCAValidation:

    def _make_rca(self, **kwargs):
        defaults = dict(
            work_item_id=uuid.uuid4(),
            root_cause_category=RootCauseCategory.DATABASE,
            timeline="14:00 alert fired, 14:10 fix applied",
            fix_applied="Restarted primary DB and promoted replica",
            prevention_steps="Add automated failover and alerting threshold",
            incident_start=datetime(2026, 5, 1, 14, 0, 0),
            incident_end=datetime(2026, 5, 1, 14, 30, 0),
        )
        defaults.update(kwargs)
        return RCA(**defaults)

    def test_complete_rca_is_valid(self):
        assert self._make_rca().is_complete is True

    def test_rca_missing_timeline_is_invalid(self):
        assert self._make_rca(timeline="").is_complete is False

    def test_rca_missing_fix_applied_is_invalid(self):
        assert self._make_rca(fix_applied="   ").is_complete is False

    def test_rca_missing_prevention_steps_is_invalid(self):
        assert self._make_rca(prevention_steps="").is_complete is False

    def test_rca_missing_start_time_is_invalid(self):
        assert self._make_rca(incident_start=None).is_complete is False

    def test_rca_missing_end_time_is_invalid(self):
        assert self._make_rca(incident_end=None).is_complete is False


class TestMTTRCalculation:

    def _make_rca(self, start, end):
        return RCA(
            work_item_id=uuid.uuid4(),
            root_cause_category=RootCauseCategory.DATABASE,
            timeline="test", fix_applied="test", prevention_steps="test",
            incident_start=start, incident_end=end,
        )

    def test_mttr_30_minutes(self):
        assert self._make_rca(datetime(2026,5,1,14,0,0), datetime(2026,5,1,14,30,0)).calculate_mttr() == 30.0

    def test_mttr_90_minutes(self):
        assert self._make_rca(datetime(2026,5,1,10,0,0), datetime(2026,5,1,11,30,0)).calculate_mttr() == 90.0

    def test_mttr_none_when_no_times(self):
        assert self._make_rca(None, None).calculate_mttr() is None

    def test_mttr_fractional_minutes(self):
        from datetime import timedelta
        start = datetime(2026, 5, 1, 14, 0, 0)
        end   = start + timedelta(seconds=90)
        assert self._make_rca(start, end).calculate_mttr() == 1.5


class TestStateMachine:

    def test_open_to_investigating(self):
        assert validate_transition(WorkItemStatus.OPEN, WorkItemStatus.INVESTIGATING) == WorkItemStatus.INVESTIGATING

    def test_investigating_to_resolved(self):
        assert validate_transition(WorkItemStatus.INVESTIGATING, WorkItemStatus.RESOLVED) == WorkItemStatus.RESOLVED

    def test_resolved_to_closed_with_rca(self):
        assert validate_transition(WorkItemStatus.RESOLVED, WorkItemStatus.CLOSED, has_complete_rca=True) == WorkItemStatus.CLOSED

    def test_closed_blocked_without_rca(self):
        with pytest.raises(ValueError, match="RCA is missing or incomplete"):
            validate_transition(WorkItemStatus.RESOLVED, WorkItemStatus.CLOSED, has_complete_rca=False)

    def test_open_cannot_jump_to_resolved(self):
        with pytest.raises(ValueError):
            validate_transition(WorkItemStatus.OPEN, WorkItemStatus.RESOLVED)

    def test_open_cannot_jump_to_closed(self):
        with pytest.raises(ValueError):
            validate_transition(WorkItemStatus.OPEN, WorkItemStatus.CLOSED)

    def test_closed_is_terminal(self):
        with pytest.raises(ValueError):
            validate_transition(WorkItemStatus.CLOSED, WorkItemStatus.OPEN)

    def test_investigating_cannot_go_back(self):
        with pytest.raises(ValueError):
            validate_transition(WorkItemStatus.INVESTIGATING, WorkItemStatus.OPEN)


class TestAlertStrategy:

    def test_rdbms_gets_p0(self):
        result = AlertStrategySelector.evaluate("RDBMS_01", ComponentType.RDBMS, "TIMEOUT", "DB down")
        assert result.priority == Priority.P0
        assert result.should_page is True
        assert "P0" in result.title

    def test_cache_gets_p2(self):
        result = AlertStrategySelector.evaluate("CACHE_01", ComponentType.CACHE, "MISS", "Cache degraded")
        assert result.priority == Priority.P2
        assert result.should_page is False
        assert "P2" in result.title

    def test_api_gets_p1(self):
        result = AlertStrategySelector.evaluate("API_01", ComponentType.API, "TIMEOUT", "Gateway slow")
        assert result.priority == Priority.P1
        assert result.should_page is True

    def test_nosql_gets_p1(self):
        result = AlertStrategySelector.evaluate("MONGO_01", ComponentType.NOSQL, "CONN_ERROR", "MongoDB down")
        assert result.priority == Priority.P1


class TestDebounceLogic:

    @pytest.mark.asyncio
    async def test_same_component_reuses_work_item(self):
        call_count = {"new": 0}

        async def mock_get_debounce(component_id):
            if call_count["new"] > 0:
                return "existing-work-item-id"
            return None

        async def mock_set_debounce(component_id, work_item_id):
            call_count["new"] += 1

        async def mock_create_work_item(signal, alert):
            return "new-work-item-id"

        async def mock_store_signal(signal, work_item_id):
            return "signal-id"

        with patch("app.services.signal_processor.get_debounce_work_item", mock_get_debounce), \
             patch("app.services.signal_processor.set_debounce_work_item", mock_set_debounce), \
             patch("app.services.signal_processor._create_work_item", mock_create_work_item), \
             patch("app.services.signal_processor._store_signal", mock_store_signal), \
             patch("app.services.signal_processor.increment_signal_counter", AsyncMock()), \
             patch("app.services.signal_processor.invalidate_dashboard_cache", AsyncMock()), \
             patch("app.services.signal_processor._increment_signal_count", AsyncMock()):

            from app.models.signal import SignalIngest, SignalSeverity
            from app.services.signal_processor import process_signal

            signal = SignalIngest(
                component_id="RDBMS_PRIMARY_01",
                component_type=ComponentType.RDBMS,
                severity=SignalSeverity.CRITICAL,
                error_type="CONNECTION_TIMEOUT",
                message="DB down",
            )

            result1 = await process_signal(signal)
            result2 = await process_signal(signal)

            assert result1["is_new"] is True
            assert result2["is_new"] is False