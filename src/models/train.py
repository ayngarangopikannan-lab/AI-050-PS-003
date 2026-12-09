from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from .coach import Coach
from .route import Route


@dataclass
class Train:
    train_id: str
    train_name: str
    route: Route
    coaches: List[Coach] = field(default_factory=list)
    departure_datetime: Optional[datetime] = None
    classes: List[str] = field(default_factory=lambda: ["SL", "3A", "2A"])
    quota_config: Dict[str, Any] = field(default_factory=dict)
    fare_config: Dict[str, Any] = field(default_factory=dict)
    policy_config: Dict[str, Any] = field(default_factory=dict)
