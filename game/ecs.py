"""
Mini-ECS (Entity Component System) ultra-léger avec mémoire IA.
"""

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Type, TypeVar

T = TypeVar("T")


@dataclass(slots=True)
class Transform:
    x: float
    y: float
    angle: float = 0.0


@dataclass(slots=True)
class KartPhysics:
    speed: float = 0.0
    max_road_speed: float = 7.8
    max_grass_speed: float = 3.4
    accel_rate: float = 1.6


@dataclass(slots=True)
class Sprite:
    texture: Any
    scale_mul: float = 0.42
    angle_offset: float = 3.141592653589793



@dataclass(slots=True)
class PlayerControl:
    pass


@dataclass
class AIDriver:
    skill: float = 1.0
    hp: float = 100.0
    invuln_timer: float = 0.0
    visited: deque = field(default_factory=lambda: deque(maxlen=6))
    stuck_timer: float = 0.0
    reverse_timer: float = 0.0
    reverse_dir: float = 1.0

@dataclass(slots=True)
class RaceProgress:
    lap: int = 1
    cp1: bool = False
    cp2: bool = False
    last_cell_prog: int = 0
    lap_pct: int = 0
    total_progress: float = 0.0


class World:
    def __init__(self):
        self._next_id = 1
        self._stores: dict[Type[Any], dict[int, Any]] = {}

    def create_entity(self, *components: Any) -> int:
        eid = self._next_id
        self._next_id += 1
        for comp in components:
            self.add(eid, comp)
        return eid

    def destroy_entity(self, eid: int):
        for comp_dict in self._stores.values():
            comp_dict.pop(eid, None)

    def add(self, eid: int, component: Any) -> None:
        self._stores.setdefault(type(component), {})[eid] = component

    def get(self, eid: int, comp_type: Type[T]) -> T | None:
        return self._stores.get(comp_type, {}).get(eid)


    def query(self, *comp_types: Type[Any]):
        if not comp_types:
            return
        first, *rest = comp_types
        base = self._stores.get(first, {})
        for eid, c0 in base.items():
            comps = [c0]
            ok = True
            for ct in rest:
                c = self._stores.get(ct, {}).get(eid)
                if c is None:
                    ok = False
                    break
                comps.append(c)
            if ok:
                yield eid, comps
