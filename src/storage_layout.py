"""Load a walkable lab layout and resolve equipment storage locations."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TypeGuard

from .dsa.storage_route import shortest_route


@dataclass(frozen=True, slots=True)
class StorageLayout:
    """Hold a start point, walkable connections, and cabinet access points."""

    start: str
    graph: dict[str, list[str]]
    locations: dict[str, str]

    def route_to(self, storage_location: str) -> list[str] | None:
        """Find a route to the exact location or its rack access point."""
        location = storage_location.strip().casefold()
        rack = location.partition("/")[0].strip()
        destination = self.locations.get(location) or self.locations.get(rack)
        if destination is None:
            return None
        return shortest_route(self.graph, self.start, destination)


def _name(value: object) -> TypeGuard[str]:
    return isinstance(value, str) and bool(value.strip())


def load_layout(layout_path: Path) -> StorageLayout:
    """Read and validate the layout in O(V + E + L) for L location labels."""
    data = json.loads(layout_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise TypeError("The layout must be a JSON object.")

    start = data.get("start")
    connections = data.get("connections")
    locations = data.get("locations")
    if not _name(start) or not isinstance(connections, list):
        raise ValueError("Set a start waypoint and a list of connections.")
    if not isinstance(locations, dict):
        raise TypeError("Set a map from storage labels to waypoints.")

    graph: dict[str, list[str]] = {start: []}
    for edge in connections:
        if (
            not isinstance(edge, list)
            or len(edge) != 2
            or not all(_name(waypoint) for waypoint in edge)
            or edge[0] == edge[1]
        ):
            raise ValueError("Each connection needs two different waypoints.")
        first, second = edge
        graph.setdefault(first, []).append(second)
        graph.setdefault(second, []).append(first)

    normalized: dict[str, str] = {}
    for label, waypoint in locations.items():
        if not _name(label) or not _name(waypoint) or waypoint not in graph:
            raise ValueError(
                "Each storage label must point to a known waypoint."
            )
        key = label.strip().casefold()
        if key in normalized:
            raise ValueError("Use each storage label only once.")
        normalized[key] = waypoint

    return StorageLayout(start, graph, normalized)
