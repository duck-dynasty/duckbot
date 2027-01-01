import re
from dataclasses import dataclass
from fractions import Fraction
from functools import cache
from math import gcd, isqrt, lcm
from typing import List, Optional, Tuple

MAX_BELT_RATE = 1200


@dataclass(eq=False)
class Belt:
    source: str
    rate: Fraction
    dest: str = ""
    loop: bool = False


class Balancer:
    def __init__(self, inputs: List[Fraction], outputs: List[Fraction]):
        self.belts: List[Belt] = []
        self.splitters = 0
        self.mergers = 0
        feeds = [self._belt(f"input_{i}", rate) for i, rate in enumerate(inputs)]
        if sum(inputs) <= MAX_BELT_RATE:
            feeds = [self._merge(feeds)]
        received = [[] for _ in outputs]
        self._feed_all(feeds, outputs, received)
        for i, belts in enumerate(received):
            self._merge(belts).dest = f"output_{i}"

    def _belt(self, source: str, rate: Fraction, loop: bool = False) -> Belt:
        belt = Belt(source, rate, loop=loop)
        self.belts.append(belt)
        return belt

    def _split(self, belt: Belt, ways: int) -> List[Belt]:
        belt.dest = f"splitter_{self.splitters}"
        self.splitters += 1
        return [self._belt(belt.dest, belt.rate / ways) for _ in range(ways)]

    def _merge(self, belts: List[Belt]) -> Belt:
        while len(belts) > 1:
            merging, belts = belts[:3], belts[3:]
            merger = f"merger_{self.mergers}"
            self.mergers += 1
            for belt in merging:
                belt.dest = merger
            belts = belts + [self._belt(merger, sum(b.rate for b in merging), loop=all(b.loop for b in merging))]
        return belts[0]

    def _feed_all(self, feeds: List[Belt], demands: List[Fraction], received: List[List[Belt]]):
        remaining = list(demands)
        for feed in feeds:
            portions, left = [], feed.rate
            for i, demand in enumerate(remaining):
                portions.append(min(left, demand))
                left -= portions[i]
                remaining[i] -= portions[i]
            self._feed(feed, portions, received)

    def _feed(self, feed: Belt, demands: List[Fraction], received: List[List[Belt]]):
        if feed.rate in demands:
            received[demands.index(feed.rate)].append(feed)
            return

        units = _to_units(demands)
        plan = _plan_splits(units, int(sum(units) * MAX_BELT_RATE / feed.rate))
        if plan is None:
            # the loopback would overflow the belt, so balance each half on its own
            self._feed_all(self._split(feed, 2), demands, received)
            return

        width, factors = plan
        remaining = units + [width - sum(units)]
        loops = []
        entry = self._belt("", feed.rate * width / sum(units))
        belts = [entry]
        for factor in factors:
            belts = [b for belt in belts for b in self._split(belt, factor)]
            width //= factor
            for i, sink in enumerate(received + [loops]):
                count, remaining[i] = divmod(remaining[i], width)
                sink.extend(belts[:count])
                belts = belts[count:]

        for belt in loops:
            belt.loop = True
        self._merge([feed] + loops).dest = entry.dest
        self.belts.remove(entry)


def balance(inputs: str, outputs: str) -> Balancer:
    in_rates, out_rates = _parse_rates(inputs), _parse_rates(outputs)
    snapped = _snap_rates(in_rates + out_rates)
    split = len(in_rates)
    snapped_in, snapped_out = snapped[:split], snapped[split:]
    if sum(snapped_in) == sum(snapped_out):
        return Balancer(snapped_in, snapped_out)
    if sum(in_rates) == sum(out_rates):
        return Balancer(in_rates, out_rates)
    leftover = sum(snapped_in) - sum(snapped_out)
    if 0 < leftover <= MAX_BELT_RATE:
        return Balancer(snapped_in, snapped_out + [leftover])
    raise ValueError(f"Inputs total {float(sum(in_rates)):.10g}/min, but outputs total {float(sum(out_rates)):.10g}/min.")


def _parse_rates(text: str) -> List[Fraction]:
    rates = [Fraction(str(round(float(rate), 6))) for rate in re.split(r"[\s,/]+", text.strip(" ,/"))]
    if any(rate <= 0 or rate > MAX_BELT_RATE for rate in rates):
        raise ValueError(f"Rates must be more than 0 and at most {MAX_BELT_RATE}/min.")
    return rates


def _snap_rates(rates: List[Fraction]) -> List[Fraction]:
    """Turns rounded repeating decimals like 33.33 back into fractions like 100/3."""
    fractions = [(rate, rate.limit_denominator(isqrt(10 ** _decimal_places(rate)))) for rate in rates if _decimal_places(rate) > 1]
    simple = [fraction for rate, fraction in fractions if abs(fraction - rate) < _last_digit(rate) / 2]

    def snap(rate: Fraction) -> Fraction:
        # 33.34 is also 100/3 when it is listed with 33.33 to make up the total
        nearest = min(simple, key=lambda fraction: abs(fraction - rate), default=rate)
        return nearest if _decimal_places(rate) > 1 and abs(nearest - rate) < _last_digit(rate) else rate

    return [snap(rate) for rate in rates]


def _decimal_places(rate: Fraction) -> int:
    return next((places for places in range(7) if 10**places % rate.denominator == 0), 0)


def _last_digit(rate: Fraction) -> Fraction:
    return Fraction(1, 10 ** _decimal_places(rate))


def _to_units(rates: List[Fraction]) -> List[int]:
    scale = lcm(*(r.denominator for r in rates))
    units = [int(r * scale) for r in rates]
    return [u // gcd(*units) for u in units]


def _plan_splits(units: List[int], max_width: int) -> Optional[Tuple[int, List[int]]]:
    """Returns the number of equal parts to split into, and the splits to get there. Parts not in units loop back."""
    total = sum(units)
    widths = [2**a * 3**b for a in range(total.bit_length() + 1) for b in range(total.bit_length() + 1)]
    plans = [(*_cheapest_splits(units + [width - total], width), width) for width in widths if total <= width <= min(2 * total, max_width)]
    if not plans:
        return None
    _, factors, width = min(plans, key=lambda plan: (plan[0], plan[2]))
    return width, factors


def _cheapest_splits(shares: List[int], width: int) -> Tuple[int, List[int]]:
    @cache
    def cheapest(width: int) -> Tuple[int, List[int]]:
        splitters = sum(s % width for s in shares) // width
        if splitters == 0:
            return 0, []
        options = []
        for factor in (f for f in (2, 3) if width % f == 0):
            child = width // factor
            cost, factors = cheapest(child)
            # each merger removes two belts, so a splitter costs as much as two belts to merge
            options.append((2 * splitters + sum(s % width // child for s in shares) + cost, [factor] + factors))
        return min(options)

    return cheapest(width)
