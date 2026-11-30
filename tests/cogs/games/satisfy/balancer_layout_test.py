from itertools import pairwise
from unittest import mock

import pytest

from duckbot.cogs.games.satisfy.balancer import balance, parse_rates
from duckbot.cogs.games.satisfy.balancer_layout import half_size, kind, layout

EXAMPLES = [("30", "30"), ("30", "15/15"), ("30", "1/29"), ("60", "29/31"), ("1200", "240/240/240/240/240"), ("100", "2/3/5/7/11/13/17/19/23"), ("780/480/270", "571/503/456")]


@pytest.fixture(params=EXAMPLES, ids=lambda example: " to ".join(example))
def balancer(request):
    inputs, outputs = request.param
    return balance(parse_rates(inputs), parse_rates(outputs))


def side(drawing, node, cell):
    (x, y), (half_width, half_height) = drawing.cells[node], half_size(node)
    return {(0, half_height): "n", (half_width, 0): "e", (0, -half_height): "s", (-half_width, 0): "w"}[(cell[0] - x, cell[1] - y)]


def segments(path):
    """Unit steps along the path."""
    steps = []
    for (ax, ay), (bx, by) in pairwise(path):
        assert (ax == bx) != (ay == by)
        dx, dy = (bx > ax) - (bx < ax), (by > ay) - (by < ay)
        steps += [((ax + dx * i, ay + dy * i), (ax + dx * (i + 1), ay + dy * (i + 1))) for i in range(abs(bx - ax) + abs(by - ay))]
    return steps


def test_layout_draws_every_belt(balancer):
    drawing = layout(balancer)
    assert set(drawing.paths) == set(balancer.belts)


def test_layout_connects_one_belt_per_side(balancer):
    drawing = layout(balancer)
    leaving = [(belt.source, side(drawing, belt.source, path[0])) for belt, path in drawing.paths.items()]
    entering = [(belt.dest, side(drawing, belt.dest, path[-1])) for belt, path in drawing.paths.items()]
    assert len(set(leaving + entering)) == len(leaving + entering)
    assert all(s in {"splitter": "wne"}.get(kind(node), "n") for node, s in leaving)
    assert all(s in {"merger": "wse"}.get(kind(node), "s") for node, s in entering)


def test_layout_belts_never_overlap(balancer):
    steps = [frozenset(step) for path in layout(balancer).paths.values() for step in segments(path)]
    assert len(set(steps)) == len(steps)


def test_layout_belts_avoid_nodes(balancer):
    drawing = layout(balancer)
    for path in drawing.paths.values():
        cells = [end for _, end in segments(path)][:-1]
        for node, (x, y) in drawing.cells.items():
            half_width, half_height = half_size(node)
            assert not any(abs(cx - x) <= half_width and abs(cy - y) <= half_height for cx, cy in cells)


@mock.patch("duckbot.cogs.games.satisfy.balancer_layout._Router.route", return_value=None)
def test_layout_no_routes_raises(mock_route):
    with pytest.raises(ValueError, match="too tangled"):
        layout(balance(parse_rates("30"), parse_rates("15/15")))
