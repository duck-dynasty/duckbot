import heapq
from dataclasses import dataclass
from itertools import permutations
from math import dist
from typing import Dict, List, Optional, Tuple

import graphviz

from .balancer import Balancer, Belt

Cell = Tuple[int, int]

_NORTH, _EAST, _SOUTH, _WEST = (0, 1), (1, 0), (0, -1), (-1, 0)
_OUT_SIDES = {"input": [_NORTH], "splitter": [_WEST, _NORTH, _EAST], "merger": [_NORTH]}
_IN_SIDES = {"output": [_SOUTH], "splitter": [_SOUTH], "merger": [_WEST, _SOUTH, _EAST]}
_SCALES = [9, 12, 16, 24]
_TURN_COST = 4
_CROSS_COST = 6
_CORNER = "corner"


@dataclass
class Layout:
    cells: Dict[str, Cell]
    paths: Dict[Belt, List[Cell]]


def kind(node: str) -> str:
    return node.split("_")[0]


def half_size(node: str) -> Cell:
    return (1, 1) if kind(node) in ("splitter", "merger") else (2, 1)


def layout(balancer: Balancer) -> Layout:
    positions = _positions(balancer)
    out_sides, in_sides = _sides(balancer, positions)
    for scale in _SCALES:
        cells = {node: (round(x * scale), round(y * scale)) for node, (x, y) in positions.items()}
        starts = {belt: _stub(belt.source, cells, side) for belt, side in out_sides.items()}
        ends = {belt: _stub(belt.dest, cells, side) for belt, side in in_sides.items()}
        paths = _Router(cells, starts, ends).route()
        if paths is not None:
            return Layout(cells, paths)
    raise ValueError("That balancer is too tangled to draw.")


def _positions(balancer: Balancer) -> Dict[str, Tuple[float, float]]:
    graph = graphviz.Digraph(graph_attr={"rankdir": "BT", "nodesep": "0.17", "ranksep": "0.35"}, node_attr={"shape": "box", "width": "0.5", "height": "0.5", "fixedsize": "shape"})
    for belt in balancer.belts:
        graph.edge(belt.source, belt.dest, constraint=str(not belt.loop).lower())
    lines = [line.split() for line in graph.pipe(format="plain", encoding="utf-8").splitlines()]
    return {line[1]: (float(line[2]), float(line[3])) for line in lines if line[0] == "node"}


def _sides(balancer: Balancer, positions: Dict[str, Tuple[float, float]]) -> Tuple[Dict[Belt, Cell], Dict[Belt, Cell]]:
    out_sides, in_sides = {}, {}
    for node in positions:
        leaving = [belt for belt in balancer.belts if belt.source == node]
        entering = [belt for belt in balancer.belts if belt.dest == node]
        out_sides |= _facing_sides(leaving, [positions[belt.dest] for belt in leaving], positions[node], _OUT_SIDES.get(kind(node), []))
        in_sides |= _facing_sides(entering, [positions[belt.source] for belt in entering], positions[node], _IN_SIDES.get(kind(node), []))
    return out_sides, in_sides


def _facing_sides(belts: List[Belt], others: List[Tuple[float, float]], position: Tuple[float, float], sides: List[Cell]) -> Dict[Belt, Cell]:
    """Picks a different side for each belt, so the belts point as close as possible to their other ends."""

    def facing(picked: Tuple[Cell, ...]) -> float:
        return sum(((x - position[0]) * dx + (y - position[1]) * dy) / dist((x, y), position) for (x, y), (dx, dy) in zip(others, picked))

    return dict(zip(belts, max(permutations(sides, len(belts)), key=facing)))


def _stub(node: str, cells: Dict[str, Cell], side: Cell) -> Tuple[Cell, Cell, Cell]:
    """Returns the cell on the edge of the node, the cell just outside of it, and the side."""
    (x, y), (dx, dy), (half_width, half_height) = cells[node], side, half_size(node)
    edge = (x + dx * half_width, y + dy * half_height)
    return edge, _step(edge, side), side


def _step(cell: Cell, direction: Cell) -> Cell:
    return cell[0] + direction[0], cell[1] + direction[1]


class _Router:
    """Routes each belt along grid cells with A*. Belts can cross, but never overlap."""

    def __init__(self, cells: Dict[str, Cell], starts: Dict[Belt, Tuple[Cell, Cell, Cell]], ends: Dict[Belt, Tuple[Cell, Cell, Cell]]):
        self.starts = starts
        self.ends = ends
        self.blocked = {(x + i, y + j) for node, (x, y) in cells.items() for i in range(-half_size(node)[0], half_size(node)[0] + 1) for j in range(-1, 2)}
        self.reserved = {stub: belt for stubs in (starts, ends) for belt, (_, stub, _) in stubs.items()}
        xs, ys = zip(*cells.values())
        self.low = (min(xs) - 6, min(ys) - 6)
        self.high = (max(xs) + 6, max(ys) + 6)
        self.used = {}

    def route(self) -> Optional[Dict[Belt, List[Cell]]]:
        paths = {}
        for belt in sorted(self.starts, key=lambda b: dist(self.starts[b][1], self.ends[b][1])):
            steps = self._search(belt)
            if steps is None:
                return None
            for cell, direction in steps:
                axis = direction[0] != 0
                self.used[cell] = axis if self.used.get(cell, axis) == axis else _CORNER
            paths[belt] = _corners([self.starts[belt][0]] + [cell for cell, _ in steps] + [self.ends[belt][0]])
        return paths

    def _search(self, belt: Belt) -> Optional[List[Tuple[Cell, Cell]]]:
        _, start, direction = self.starts[belt]
        _, end, (dx, dy) = self.ends[belt]
        first, last = (start, direction), (end, (-dx, -dy))
        queue, costs, previous = [(0, 0, first)], {first: 0}, {}
        while queue:
            _, cost, state = heapq.heappop(queue)
            if state == last:
                return _trace(previous, state)
            for extra, following in self._moves(belt, *state):
                if cost + extra < costs.get(following, float("inf")):
                    costs[following] = cost + extra
                    previous[following] = state
                    (x, y), _ = following
                    heapq.heappush(queue, (cost + extra + abs(x - end[0]) + abs(y - end[1]), cost + extra, following))
        return None

    def _moves(self, belt: Belt, cell: Cell, direction: Cell):
        dx, dy = direction
        if cell not in self.used:
            yield _TURN_COST, (cell, (dy, dx))
            yield _TURN_COST, (cell, (-dy, -dx))
        ahead = _step(cell, direction)
        if self._is_open(belt, ahead, axis=dx != 0):
            yield 1 + (_CROSS_COST if ahead in self.used else 0), (ahead, direction)

    def _is_open(self, belt: Belt, cell: Cell, axis: bool) -> bool:
        in_bounds = self.low[0] <= cell[0] <= self.high[0] and self.low[1] <= cell[1] <= self.high[1]
        return in_bounds and cell not in self.blocked and self.reserved.get(cell, belt) is belt and self.used.get(cell) in (None, not axis)


def _trace(previous: Dict, state: Tuple[Cell, Cell]) -> List[Tuple[Cell, Cell]]:
    steps = [state]
    while steps[-1] in previous:
        steps.append(previous[steps[-1]])
    return steps[::-1]


def _corners(path: List[Cell]) -> List[Cell]:
    path = list(dict.fromkeys(path))
    straight = [a[0] == c[0] or a[1] == c[1] for a, c in zip(path, path[2:])]
    return [path[0]] + [cell for cell, skip in zip(path[1:], straight) if not skip] + [path[-1]]
