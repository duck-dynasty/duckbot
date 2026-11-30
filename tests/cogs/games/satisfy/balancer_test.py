from collections import defaultdict
from fractions import Fraction

import pytest

from duckbot.cogs.games.satisfy.balancer import MAX_BELT_RATE, balance


def assert_balanced(inputs, outputs):
    balancer = balance(inputs, outputs)
    into, out_of = defaultdict(list), defaultdict(list)
    for belt in balancer.belts:
        assert 0 < belt.rate <= MAX_BELT_RATE
        into[belt.dest].append(belt.rate)
        out_of[belt.source].append(belt.rate)

    splitters = [f"splitter_{i}" for i in range(balancer.splitters)]
    mergers = [f"merger_{i}" for i in range(balancer.mergers)]
    for splitter in splitters:
        assert len(into[splitter]) == 1
        assert out_of[splitter] in ([into[splitter][0] / 2] * 2, [into[splitter][0] / 3] * 3)
    for merger in mergers:
        assert len(into[merger]) in (2, 3)
        assert out_of[merger] == [sum(into[merger])]
    assert {n: r for n, r in out_of.items() if n not in splitters + mergers} == {f"input_{i}": [Fraction(r)] for i, r in enumerate(inputs.split("/"))}
    assert {n: r for n, r in into.items() if n not in splitters + mergers} == {f"output_{i}": [Fraction(r)] for i, r in enumerate(outputs.split("/"))}
    return balancer


def output_rates(balancer):
    rates = {belt.dest: belt.rate for belt in balancer.belts if belt.dest.startswith("output")}
    return [rates[f"output_{i}"] for i in range(len(rates))]


@pytest.mark.parametrize(
    "inputs, outputs, splitters, mergers",
    [
        ("30", "30", 0, 0),
        ("30", "10/10/10", 1, 0),
        ("30", "1/29", 4, 3),
        ("60", "6/6/6/6/6/6/6/6/6/6", 7, 1),
        ("15/15", "30", 0, 1),
        ("30/30", "20/20/20", 1, 1),
        ("1200", "123.456/345.678/730.866", 20, 12),
        ("99.99", "33.33/33.33/33.33", 1, 0),
        ("820", "/".join(str(r) for r in range(1, 41)), 67, 56),
        # the loop does not fit on the input belt
        ("1200", "240/240/240/240/240", 5, 3),
        ("1200", "1/1199", 7, 7),
        # the inputs do not fit on one belt
        ("780/480/270", "1200/330", 2, 4),
    ],
)
def test_balance(inputs, outputs, splitters, mergers):
    balancer = assert_balanced(inputs, outputs)
    assert (balancer.splitters, balancer.mergers) == (splitters, mergers)


@pytest.mark.parametrize("outputs", ["1/29", "1 29", "1,29", " 1 / 29, "])
def test_balance_separators(outputs):
    assert output_rates(balance("30", outputs)) == [1, 29]


@pytest.mark.parametrize(
    "inputs, outputs, expected",
    [
        ("100", "33.33/33.33/33.33", [Fraction(100, 3)] * 3),
        ("100", "33.33/33.33/33.34", [Fraction(100, 3)] * 3),
        ("66.67", "33.33/33.33", [Fraction(100, 3)] * 2),
        ("1200", "/".join(["171.43"] * 7), [Fraction(1200, 7)] * 7),
    ],
)
def test_balance_repeating_decimals(inputs, outputs, expected):
    assert output_rates(balance(inputs, outputs)) == expected


@pytest.mark.parametrize("inputs, outputs", [("30", "25"), ("60", "60.004")])
def test_balance_totals_differ_raises(inputs, outputs):
    with pytest.raises(ValueError, match=f"Inputs total {inputs}/min, but outputs total {outputs}/min."):
        balance(inputs, outputs)


@pytest.mark.parametrize("rate", ["", "ore", "0", "1201", "inf"])
def test_balance_invalid_rate_raises(rate):
    with pytest.raises(ValueError):
        balance(rate, rate)
