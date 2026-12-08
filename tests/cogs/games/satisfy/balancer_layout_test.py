import pytest

from duckbot.cogs.games.satisfy.balancer import Balancer, balance
from duckbot.cogs.games.satisfy.balancer_layout import layout


@pytest.fixture(params=[("30", "30"), ("30", "1/29"), ("1200", "240/240/240/240/240"), ("100", "2/3/5/7/11/13/17/19/23"), ("780/480/270", "571/503/456")])
def balancer(request) -> Balancer:
    return balance(*request.param)


def test_layout_draws_every_belt(balancer):
    assert set(layout(balancer).paths) == set(balancer.belts)


def test_layout_one_belt_per_side(balancer):
    paths = layout(balancer).paths.values()
    ends = [path[0] for path in paths] + [path[-1] for path in paths]
    assert len(ends) == len(set(ends))


def test_layout_splitters_fed_from_south_mergers_leave_north(balancer):
    result = layout(balancer)
    for belt, path in result.paths.items():
        if belt.dest.startswith("splitter"):
            assert path[-1][1] < result.cells[belt.dest][1]
        if belt.source.startswith("merger"):
            assert path[0][1] > result.cells[belt.source][1]


def test_layout_belts_are_right_angled(balancer):
    for path in layout(balancer).paths.values():
        assert all((ax == bx) != (ay == by) for (ax, ay), (bx, by) in zip(path, path[1:]))


def test_layout_belts_do_not_overlap(balancer):
    steps = [step for path in layout(balancer).paths.values() for step in unit_steps(path)]
    assert len(steps) == len(set(steps))


def test_layout_belts_avoid_buildings(balancer):
    result = layout(balancer)
    for path in result.paths.values():
        inside = {cell for step in unit_steps(path) for cell in step} - {path[0], path[-1]}
        assert not any(abs(x - cx) <= 1 and abs(y - cy) <= 1 for x, y in inside for cx, cy in result.cells.values())


def unit_steps(path):
    cells = [path[0]]
    for x, y in path[1:]:
        while cells[-1] != (x, y):
            cx, cy = cells[-1]
            cells.append((cx + (x > cx) - (x < cx), cy + (y > cy) - (y < cy)))
    return [frozenset(step) for step in zip(cells, cells[1:])]
