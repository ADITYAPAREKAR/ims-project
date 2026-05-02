"""
Work Item State Machine — State Design Pattern
Assignment requirement: Manage transitions
OPEN → INVESTIGATING → RESOLVED → CLOSED using the State Pattern.
Key rule: CLOSED is rejected if RCA is missing or incomplete.
"""

from abc import ABC, abstractmethod
import logging

from app.models.work_item import WorkItemStatus

logger = logging.getLogger(__name__)


class WorkItemState(ABC):
    @abstractmethod
    def get_status(self) -> WorkItemStatus:
        pass

    @abstractmethod
    def can_transition_to(self, new_status: WorkItemStatus) -> bool:
        pass

    def transition_to(self, new_status: WorkItemStatus, has_complete_rca: bool = False) -> "WorkItemState":
        if not self.can_transition_to(new_status):
            raise ValueError(
                f"Invalid transition: {self.get_status()} → {new_status}. "
                f"Allowed from {self.get_status()}: {self._allowed_transitions()}"
            )
        if new_status == WorkItemStatus.CLOSED and not has_complete_rca:
            raise ValueError(
                "Cannot transition to CLOSED: RCA is missing or incomplete. "
                "Please submit a complete Root Cause Analysis first."
            )
        new_state = STATE_MAP[new_status]
        logger.info(f"Work Item transitioned: {self.get_status()} → {new_status}")
        return new_state

    @abstractmethod
    def _allowed_transitions(self) -> list:
        pass


class OpenState(WorkItemState):
    """OPEN — Initial state. Can only move to INVESTIGATING."""

    def get_status(self) -> WorkItemStatus:
        return WorkItemStatus.OPEN

    def can_transition_to(self, new_status: WorkItemStatus) -> bool:
        return new_status == WorkItemStatus.INVESTIGATING

    def _allowed_transitions(self) -> list:
        return [WorkItemStatus.INVESTIGATING]


class InvestigatingState(WorkItemState):
    """INVESTIGATING — Team working on it. Can only move to RESOLVED."""

    def get_status(self) -> WorkItemStatus:
        return WorkItemStatus.INVESTIGATING

    def can_transition_to(self, new_status: WorkItemStatus) -> bool:
        return new_status == WorkItemStatus.RESOLVED

    def _allowed_transitions(self) -> list:
        return [WorkItemStatus.RESOLVED]


class ResolvedState(WorkItemState):
    """RESOLVED — Fixed but RCA not submitted. Can only move to CLOSED with complete RCA."""

    def get_status(self) -> WorkItemStatus:
        return WorkItemStatus.RESOLVED

    def can_transition_to(self, new_status: WorkItemStatus) -> bool:
        return new_status == WorkItemStatus.CLOSED

    def _allowed_transitions(self) -> list:
        return [WorkItemStatus.CLOSED]


class ClosedState(WorkItemState):
    """CLOSED — Terminal state. No further transitions."""

    def get_status(self) -> WorkItemStatus:
        return WorkItemStatus.CLOSED

    def can_transition_to(self, new_status: WorkItemStatus) -> bool:
        return False

    def _allowed_transitions(self) -> list:
        return []


STATE_MAP: dict[WorkItemStatus, WorkItemState] = {
    WorkItemStatus.OPEN:          OpenState(),
    WorkItemStatus.INVESTIGATING:  InvestigatingState(),
    WorkItemStatus.RESOLVED:      ResolvedState(),
    WorkItemStatus.CLOSED:        ClosedState(),
}


def get_state(status: WorkItemStatus) -> WorkItemState:
    return STATE_MAP[status]


def validate_transition(
    current_status: WorkItemStatus,
    new_status: WorkItemStatus,
    has_complete_rca: bool = False,
) -> WorkItemStatus:
    current_state = get_state(current_status)
    new_state     = current_state.transition_to(new_status, has_complete_rca)
    return new_state.get_status()