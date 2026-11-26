from __future__ import annotations

from abc import ABC, abstractmethod
from models import MarketEvent, Signal


class BaseStrategy(ABC):
    name: str = "base"
    layer: str = "layer2"
    enabled: bool = True

    @abstractmethod
    def evaluate(self, event: MarketEvent) -> list[Signal]:
        raise NotImplementedError
