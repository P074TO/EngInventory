"""Find a route with the fewest walkable graph connections.

Operation                  Time            Extra space
Breadth-first search       O(V + E)        O(V)

V counts accessible waypoints and E counts passages. The existing custom
queue visits each waypoint once. The graph itself uses O(V + E) space.
"""

from .queue import Queue


def shortest_route(
    graph: dict[str, list[str]], start: str, destination: str
) -> list[str] | None:
    """Return the route in walking order, or None for an unreachable target."""
    if start not in graph or destination not in graph:
        return None

    frontier = Queue[str]()
    frontier.enqueue(start)
    predecessor: dict[str, str | None] = {start: None}
    while not frontier.is_empty():
        waypoint = frontier.dequeue()
        if waypoint == destination:
            path: list[str] = []
            step: str | None = waypoint
            while step is not None:
                path.append(step)
                step = predecessor[step]
            path.reverse()
            return path
        for neighbor in graph[waypoint]:
            if neighbor not in predecessor:
                predecessor[neighbor] = waypoint
                frontier.enqueue(neighbor)
    return None
