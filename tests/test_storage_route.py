"""Exercise graph traversal and shelf-to-waypoint mapping."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from src.dsa.storage_route import shortest_route
from src.storage_layout import load_layout


class StorageRouteTests(unittest.TestCase):
    """Check short, cyclic, disconnected, and unmapped routes."""

    def test_route_uses_fewest_walkable_connections(self) -> None:
        graph = {
            "Counter": ["Side A", "Main"],
            "Side A": ["Counter", "Side B"],
            "Side B": ["Side A", "Rack"],
            "Main": ["Counter", "Rack"],
            "Rack": ["Main", "Side B"],
            "Other room": [],
        }
        self.assertEqual(
            shortest_route(graph, "Counter", "Rack"),
            ["Counter", "Main", "Rack"],
        )
        self.assertEqual(
            shortest_route(graph, "Counter", "Counter"), ["Counter"]
        )
        self.assertIsNone(shortest_route(graph, "Counter", "Other room"))
        self.assertIsNone(shortest_route(graph, "Counter", "Unknown"))

    def test_layout_reuses_one_access_point_for_stacked_shelves(self) -> None:
        path = Path(__file__).resolve().parents[1] / "src" / "demo_layout.json"
        layout = load_layout(path)
        self.assertEqual(
            layout.route_to("rack a / shelf 2"),
            ["Dispensing counter", "Main aisle entrance", "Rack A access"],
        )
        self.assertEqual(
            layout.route_to("Rack A / Shelf 1"),
            layout.route_to("Rack A / Shelf 2"),
        )
        self.assertIsNone(layout.route_to("Unmapped rack / shelf 1"))

    def test_layout_rejects_targets_without_a_waypoint(self) -> None:
        with TemporaryDirectory() as folder:
            path = Path(folder) / "storage_layout.json"
            path.write_text(
                json.dumps(
                    {
                        "start": "Counter",
                        "connections": [["Counter", "Aisle"]],
                        "locations": {"Rack A": "Unknown"},
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "known waypoint"):
                load_layout(path)
