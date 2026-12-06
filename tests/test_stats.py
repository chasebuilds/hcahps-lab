"""Statistics helpers: Wilson interval, z-test, Benjamini-Hochberg, correlation."""

import math

import pytest

from hcahps_lab.stats import (
    bh_adjust,
    mean,
    median,
    norm_sf,
    pct,
    pearson,
    two_prop_z,
    wilson,
)


@pytest.mark.parametrize("frac,out", [(0, 0.0), (1, 100.0), (0.5, 50.0), (0.12345, 12.3),
                                       (0.6667, 66.7), (0.0004, 0.0), (0.9996, 100.0)])
def test_pct_rounds_to_one_decimal(frac, out):
    assert pct(frac) == out


@pytest.mark.parametrize("vals,out", [([1], 1), ([1, 3], 2), ([1, 2, 6], 3), ([0.5, 0.5], 0.5)])
def test_mean(vals, out):
    assert mean(vals) == out


@pytest.mark.parametrize("vals,out", [([5], 5), ([3, 1], 2), ([1, 9, 2], 2), ([4, 1, 3, 2], 2.5)])
def test_median(vals, out):
    assert median(vals) == out


@pytest.mark.parametrize("fn", [mean, median])
def test_empty_inputs_raise(fn):
    with pytest.raises(ValueError):
        fn([])


@pytest.mark.parametrize("p,n,lo,hi", [
    (0.5, 100, 0.4038, 0.5962),
    (0.0, 20, 0.0, 0.1611),
    (1.0, 20, 0.8389, 1.0),
    (0.7, 50, 0.5625, 0.8090),
    (0.25, 400, 0.2103, 0.2943),
])
def test_wilson_known_values(p, n, lo, hi):
    a, b = wilson(p, n)
    assert a == pytest.approx(lo, abs=2e-3) and b == pytest.approx(hi, abs=2e-3)


@pytest.mark.parametrize("n", [1, 5, 30, 100, 1000])
@pytest.mark.parametrize("p", [0.0, 0.1, 0.5, 0.9, 1.0])
def test_wilson_stays_inside_zero_one_and_brackets_p(p, n):
    lo, hi = wilson(p, n)
    assert 0 <= lo <= p <= hi <= 1


@pytest.mark.parametrize("n", [10, 100, 1000])
def test_wilson_narrows_as_n_grows(n):
    a = wilson(0.5, n)
    b = wilson(0.5, n * 4)
    assert (b[1] - b[0]) < (a[1] - a[0])


def test_wilson_is_symmetric_at_half():
    lo, hi = wilson(0.5, 60)
    assert lo + hi == pytest.approx(1.0)


@pytest.mark.parametrize("p,n", [(0.5, 0), (0.5, -3), (-0.1, 10), (1.1, 10)])
def test_wilson_rejects_bad_input(p, n):
    with pytest.raises(ValueError):
        wilson(p, n)


def test_norm_sf_anchors():
    assert norm_sf(0) == pytest.approx(0.5)
    assert norm_sf(1.959964) == pytest.approx(0.025, abs=1e-5)
    assert norm_sf(-1.959964) == pytest.approx(0.975, abs=1e-5)


def test_two_prop_z_equal_rates_give_p_one():
    z, p = two_prop_z(50, 100, 50, 100)
    assert z == 0 and p == 1


def test_two_prop_z_known_value():
    z, p = two_prop_z(60, 100, 40, 100)
    assert z == pytest.approx(2.828, abs=1e-3) and p == pytest.approx(0.00468, abs=1e-4)


def test_two_prop_z_sign_follows_first_group():
    assert two_prop_z(30, 100, 60, 100)[0] < 0 < two_prop_z(60, 100, 30, 100)[0]


def test_two_prop_z_symmetric_p():
    assert two_prop_z(30, 90, 50, 110)[1] == pytest.approx(two_prop_z(50, 110, 30, 90)[1])


@pytest.mark.parametrize("x1,x2", [(0, 0), (100, 100)])
def test_two_prop_z_no_variance_is_not_significant(x1, x2):
    assert two_prop_z(x1, 100, x2, 100) == (0.0, 1.0)


@pytest.mark.parametrize("n1,n2", [(0, 10), (10, 0)])
def test_two_prop_z_needs_both_groups(n1, n2):
    with pytest.raises(ValueError):
        two_prop_z(1, n1, 1, n2)


def test_bh_known_example():
    ps = [0.01, 0.04, 0.03, 0.005]
    assert bh_adjust(ps) == pytest.approx([0.02, 0.04, 0.04, 0.02])


def test_bh_keeps_input_order():
    q = bh_adjust([0.5, 0.001, 0.2])
    assert q[1] < q[2] < q[0]


def test_bh_is_monotone_in_p():
    ps = [0.9, 0.01, 0.2, 0.03, 0.5, 0.04]
    q = bh_adjust(ps)
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    assert all(q[order[i]] <= q[order[i + 1]] + 1e-12 for i in range(len(ps) - 1))


@pytest.mark.parametrize("ps", [[0.2], [0.5, 0.5], [0.0, 0.0, 0.0], [1.0, 1.0]])
def test_bh_never_below_p_and_never_above_one(ps):
    q = bh_adjust(ps)
    assert all(p <= qq <= 1 for p, qq in zip(ps, q, strict=True))


def test_bh_empty():
    assert bh_adjust([]) == []


def test_bh_single_value_unchanged():
    assert bh_adjust([0.03]) == [0.03]


def test_pearson_perfect_and_inverse():
    assert pearson([1, 2, 3], [2, 4, 6]) == pytest.approx(1.0)
    assert pearson([1, 2, 3], [6, 4, 2]) == pytest.approx(-1.0)


def test_pearson_known_value():
    assert pearson([1, 2, 3, 4], [1, 3, 2, 4]) == pytest.approx(0.8)


def test_pearson_point_biserial_matches_formula():
    xs = [0.2, 0.4, 0.9, 0.8, 0.1, 1.0]
    ys = [0, 0, 1, 1, 0, 1]
    r = pearson(xs, ys)
    m1 = sum(x for x, y in zip(xs, ys, strict=True) if y) / 3
    m0 = sum(x for x, y in zip(xs, ys, strict=True) if not y) / 3
    mx = sum(xs) / 6
    sd = math.sqrt(sum((x - mx) ** 2 for x in xs) / 6)
    assert r == pytest.approx((m1 - m0) / sd * math.sqrt(0.25))


@pytest.mark.parametrize("xs,ys", [([1], [1]), ([], []), ([2, 2, 2], [1, 2, 3]),
                                   ([1, 2, 3], [5, 5, 5])])
def test_pearson_undefined_cases_are_none(xs, ys):
    assert pearson(xs, ys) is None


def test_pearson_length_mismatch_raises():
    with pytest.raises(ValueError):
        pearson([1, 2], [1])


@pytest.mark.parametrize("v,text", [(0.0, "<0.0001"), (0.00009, "<0.0001"), (0.0001, "0.0001"),
                                    (0.0379, "0.0379")])
def test_p_text(v, text):
    from hcahps_lab.reports import eq_text, p_text

    assert p_text(v) == text
    assert eq_text(v) == (text if text.startswith("<") else f"={text}")


def test_composite_effective_n_overstates_the_standard_error():
    import random

    rng = random.Random(7)
    n_small, n_big, p1, p2 = 200, 400, 0.6, 0.8
    means = []
    for _ in range(3000):
        a = sum(rng.random() < p1 for _ in range(n_small)) / n_small
        b = sum(rng.random() < p2 for _ in range(n_big)) / n_big
        means.append((a + b) / 2)
    m = sum(means) / len(means)
    empirical = (sum((x - m) ** 2 for x in means) / len(means)) ** 0.5
    pbar = (p1 + p2) / 2
    assert (pbar * (1 - pbar) / n_small) ** 0.5 > empirical
