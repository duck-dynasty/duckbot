from collections import defaultdict
from fractions import Fraction

import pytest

from duckbot.cogs.games.satisfy.balancer import MAX_BELT_RATE, balance, parse_rates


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
    assert {n: r for n, r in out_of.items() if n not in splitters + mergers} == {f"input_{i}": [r] for i, r in enumerate(inputs)}
    assert {n: r for n, r in into.items() if n not in splitters + mergers} == {f"output_{i}": [r] for i, r in enumerate(outputs)}
    return balancer


@pytest.mark.parametrize(
    "inputs, outputs, splitters, mergers",
    [
        ("30", "30", 0, 0),
        ("30", "15/15", 1, 0),
        ("30", "10/10/10", 1, 0),
        ("30", "10/20", 1, 1),
        ("30", "1/29", 4, 3),
        ("60", "6/6/6/6/6/6/6/6/6/6", 7, 1),
        ("15/15", "30", 0, 1),
        ("30/30", "20/20/20", 1, 1),
        ("780/780", "390/390/390/390", 2, 0),
    ],
)
def test_balance_counts(inputs, outputs, splitters, mergers):
    balancer = assert_balanced(parse_rates(inputs), parse_rates(outputs))
    assert (balancer.splitters, balancer.mergers) == (splitters, mergers)


@pytest.mark.parametrize("outputs", ["240/240/240/240/240", "1/1199", "7/53/1140", "0.5/1199.5"])
def test_balance_full_belt_loopback_stays_within_belt_limit(outputs):
    assert_balanced(parse_rates("1200"), parse_rates(outputs))


@pytest.mark.parametrize("inputs, outputs", [("1200/1200", "700/900/800"), ("780/480/270", "1200/330"), ("700/800", "500/500/500")])
def test_balance_inputs_exceed_one_belt(inputs, outputs):
    assert_balanced(parse_rates(inputs), parse_rates(outputs))


@pytest.mark.parametrize("size", range(2, 31))
def test_balance_every_two_way_split(size):
    for first in range(1, size):
        assert_balanced([Fraction(size)], [Fraction(first), Fraction(size - first)])


def test_balance_totals_differ_raises():
    with pytest.raises(ValueError, match="Inputs total 30/min, but outputs total 25/min."):
        balance(parse_rates("30"), parse_rates("10/15"))


def test_balance_precise_rates():
    assert_balanced(parse_rates("1200"), [Fraction(1, 97), Fraction(1, 89), 1200 - Fraction(1, 97) - Fraction(1, 89)])


def test_balance_many_outputs():
    rates = parse_rates("/".join(str(r) for r in range(1, 41)))
    assert_balanced([sum(rates)], rates)


@pytest.mark.parametrize("text", ["1/29", "1 29", "1,29", " 1 / 29 ", "1, 29,"])
def test_parse_rates_separators(text):
    assert parse_rates(text) == [1, 29]


def test_parse_rates_exact_decimals():
    assert parse_rates("123.456/60.004/7.5/10") == [Fraction(123456, 1000), Fraction(60004, 1000), Fraction(15, 2), 10]


@pytest.mark.parametrize(
    "inputs, outputs",
    [
        ("1200", "123.456/345.678/730.866"),
        ("30", "12.345/7.777/9.878"),
        ("30", "10.005/19.995"),
        ("30", "12.34/17.66"),
        ("99.99", "33.33/33.33/33.33"),
    ],
)
def test_balance_decimals_kept_as_typed(inputs, outputs):
    assert_balanced(parse_rates(inputs), parse_rates(outputs))


@pytest.mark.parametrize(
    "inputs, outputs, expected",
    [
        ("100", "33.33/33.33/33.33", [Fraction(100, 3)] * 3),
        ("100", "33.33/33.33/33.34", [Fraction(100, 3)] * 3),
        ("100", "33.333/33.333/33.334", [Fraction(100, 3)] * 3),
        ("66.67", "33.33/33.33", [Fraction(100, 3)] * 2),
        ("50", "16.6667/33.3333", [Fraction(50, 3), Fraction(100, 3)]),
        ("1200", "/".join(["171.43"] * 7), [Fraction(1200, 7)] * 7),
        ("1200", "/".join(["109.0909"] * 11), [Fraction(1200, 11)] * 11),
    ],
)
def test_balance_repeating_decimals(inputs, outputs, expected):
    balancer = balance(parse_rates(inputs), parse_rates(outputs))
    rates = {belt.dest: belt.rate for belt in balancer.belts}
    assert balancer.splitters < 10
    assert [rates[f"output_{i}"] for i in range(len(expected))] == expected


@pytest.mark.parametrize("inputs, outputs", [("60", "60.004"), ("60.004", "60"), ("100", "33.3/33.3/33.3"), ("30", "15/15.01")])
def test_balance_close_totals_raises(inputs, outputs):
    with pytest.raises(ValueError, match="Inputs total"):
        balance(parse_rates(inputs), parse_rates(outputs))


@pytest.mark.parametrize("text", ["", "ore", "0", "-5", "1201", "nan", "inf", "1e-9"])
def test_parse_rates_invalid_raises(text):
    with pytest.raises(ValueError):
        parse_rates(text)
