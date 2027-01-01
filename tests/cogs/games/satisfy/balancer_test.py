from fractions import Fraction

import pytest

from duckbot.cogs.games.satisfy.balancer import balance


@pytest.mark.parametrize(
    "inputs,outputs,splitters,mergers",
    [
        ("30", "30", 0, 0),
        ("30", "10/10/10", 1, 0),
        ("30", "1/29", 4, 3),
        ("60", "6/6/6/6/6/6/6/6/6/6", 7, 1),
        ("15/15", "30", 0, 1),
        ("30/30", "20/20/20", 1, 1),
        ("1200", "240/240/240/240/240", 5, 3),
        ("1200", "1/1199", 7, 7),
        ("1200", "123.456/345.678/730.866", 20, 12),
        ("99.99", "33.33/33.33/33.33", 1, 0),
        ("780/480/270", "1200/330", 2, 4),
        ("820", "/".join(str(r) for r in range(1, 41)), 67, 56),
    ],
)
def test_balance_splits_inputs_into_outputs(inputs, outputs, splitters, mergers):
    balancer = balance(inputs, outputs)
    assert (balancer.splitters, balancer.mergers) == (splitters, mergers)
    assert output_rates(balancer) == [Fraction(r) for r in outputs.split("/")]
    assert_flow_is_possible(balancer)


@pytest.mark.parametrize("outputs", ["1/29", "1 29", "1,29", " 1 / 29, "])
def test_balance_output_separators(outputs):
    assert output_rates(balance("30", outputs)) == [1, 29]


@pytest.mark.parametrize("outputs", ["33.33/33.33/33.33", "33.33/33.33/33.34", "33.333/33.333/33.334"])
def test_balance_repeating_decimals_returns_fractions(outputs):
    assert output_rates(balance("100", outputs)) == [Fraction(100, 3)] * 3


@pytest.mark.parametrize(
    "inputs,outputs,leftover",
    [
        ("10", "1,2,3", 4),
        ("1200/1200", "1200", 1200),
        ("100", "33.33/33.33", Fraction(100, 3)),
        ("100", "16.67/16.67/16.67", 50),
    ],
)
def test_balance_outputs_below_inputs_adds_leftover_output(inputs, outputs, leftover):
    balancer = balance(inputs, outputs)
    assert output_rates(balancer)[-1] == leftover
    assert sum(output_rates(balancer)) == sum(Fraction(r) for r in inputs.split("/"))
    assert_flow_is_possible(balancer)


@pytest.mark.parametrize("inputs,outputs,total", [("30", "30.004", 30), ("1200/1200", "1199", 2400)])
def test_balance_totals_differ_raises(inputs, outputs, total):
    with pytest.raises(ValueError, match=f"Inputs total {total}/min, but outputs total {outputs}/min."):
        balance(inputs, outputs)


@pytest.mark.parametrize("rate", ["", "ore", "0", "1201", "inf"])
def test_balance_invalid_rate_raises(rate):
    with pytest.raises(ValueError):
        balance(rate, rate)


def output_rates(balancer):
    rates = {b.dest: b.rate for b in balancer.belts}
    return [rates[f"output_{i}"] for i in range(len([dest for dest in rates if dest.startswith("output")]))]


def assert_flow_is_possible(balancer):
    assert all(0 < b.rate <= 1200 for b in balancer.belts)
    for i in range(balancer.splitters):
        into, out_of = rates_around(balancer, f"splitter_{i}")
        assert len(into) == 1 and len(out_of) in [2, 3]
        assert out_of == [into[0] / len(out_of)] * len(out_of)
    for i in range(balancer.mergers):
        into, out_of = rates_around(balancer, f"merger_{i}")
        assert len(into) in [2, 3] and out_of == [sum(into)]


def rates_around(balancer, node):
    return [b.rate for b in balancer.belts if b.dest == node], [b.rate for b in balancer.belts if b.source == node]
