"""
Alert Strategy — Strategy Design Pattern
Assignment requirement: Different component failures require different alert types.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
import logging

from app.models.signal import COMPONENT_PRIORITY_MAP
from app.models.work_item import Priority

logger = logging.getLogger(__name__)


@dataclass
class AlertResult:
    priority:    Priority
    title:       str
    description: str
    should_page: bool


class AlertStrategy(ABC):
    @abstractmethod
    def evaluate(self, component_id, component_type, error_type, message) -> AlertResult:
        pass

    @abstractmethod
    def get_priority(self) -> Priority:
        pass


class P0CriticalAlert(AlertStrategy):
    def get_priority(self) -> Priority:
        return Priority.P0

    def evaluate(self, component_id, component_type, error_type, message) -> AlertResult:
        logger.critical(f"[P0 ALERT] CRITICAL failure on {component_id}")
        return AlertResult(
            priority=Priority.P0,
            title=f"[P0 CRITICAL] {component_type.value} Failure: {component_id}",
            description=(
                f"Critical failure on {component_id}. "
                f"Error: {error_type} - {message}. "
                f"Immediate response required."
            ),
            should_page=True,
        )


class P1HighAlert(AlertStrategy):
    def get_priority(self) -> Priority:
        return Priority.P1

    def evaluate(self, component_id, component_type, error_type, message) -> AlertResult:
        logger.error(f"[P1 ALERT] HIGH severity on {component_id}")
        return AlertResult(
            priority=Priority.P1,
            title=f"[P1 HIGH] {component_type.value} Degraded: {component_id}",
            description=(
                f"High severity failure on {component_id}. "
                f"Error: {error_type} - {message}. "
                f"Investigate within 15 minutes."
            ),
            should_page=True,
        )


class P2MediumAlert(AlertStrategy):
    def get_priority(self) -> Priority:
        return Priority.P2

    def evaluate(self, component_id, component_type, error_type, message) -> AlertResult:
        logger.warning(f"[P2 ALERT] MEDIUM severity on {component_id}")
        return AlertResult(
            priority=Priority.P2,
            title=f"[P2 MEDIUM] {component_type.value} Issue: {component_id}",
            description=(
                f"Cache layer degraded on {component_id}. "
                f"Error: {error_type} - {message}. "
                f"Investigate within 1 hour."
            ),
            should_page=False,
        )


class P3LowAlert(AlertStrategy):
    def get_priority(self) -> Priority:
        return Priority.P3

    def evaluate(self, component_id, component_type, error_type, message) -> AlertResult:
        logger.info(f"[P3 ALERT] LOW severity on {component_id}")
        return AlertResult(
            priority=Priority.P3,
           title=f"[P3 LOW] {component_type.value} Warning: {component_id}",
            description=(
                f"Non-critical issue on {component_id}. "
                f"Error: {error_type} - {message}. "
                f"Review during business hours."
            ),
            should_page=False,
        )


class AlertStrategySelector:
    _strategies = {
        Priority.P0: P0CriticalAlert(),
        Priority.P1: P1HighAlert(),
        Priority.P2: P2MediumAlert(),
        Priority.P3: P3LowAlert(),
    }

    @classmethod
    def evaluate(cls, component_id, component_type, error_type, message) -> AlertResult:
        priority_str = COMPONENT_PRIORITY_MAP.get(component_type, "P3")
        priority     = Priority(priority_str)
        strategy     = cls._strategies[priority]
        return strategy.evaluate(component_id, component_type, error_type, message)