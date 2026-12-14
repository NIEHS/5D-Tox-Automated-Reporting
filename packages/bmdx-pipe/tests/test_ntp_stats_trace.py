"""The trace of the NTP statistics: every intermediate value of a calculation,
written by the code that computes the result.  Asking for it changes no
result, and its numbers are the ones the result was made from."""
import math

import numpy as np
import pytest

from bmdx_pipe import ntp_stats
from bmdx_pipe.ntp_stats import NONPARAMETRIC, PARAMETRIC, ntp_pairwise


def _groups(means, n=10, sd=1.0, seed=7, round_to=None):
    rng = np.random.default_rng(seed)
    out = {}
    for dose, m in zip([0.0, 1.0, 3.0, 10.0, 30.0], means):
        vals = rng.normal(m, sd, n)
        out[dose] = [float(round(v, round_to)) if round_to is not None else float(v) for v in vals]
    return out


CASES = [
    ("williams", _groups([10, 10, 10.5, 13, 16]), PARAMETRIC),
    ("dunnett", _groups([10, 10.2, 9.9, 10.1, 10.0]), PARAMETRIC),
    ("shirley", _groups([20, 19.5, 17, 14, 11], round_to=0), NONPARAMETRIC),   # with ties
    ("dunn", _groups([10, 10.2, 9.9, 10.1, 10.0], round_to=0), NONPARAMETRIC),
]


@pytest.mark.parametrize("method,groups,family", CASES, ids=[c[0] for c in CASES])
def test_asking_for_the_trace_changes_no_result(method, groups, family):
    plain = ntp_pairwise(groups, family)
    trace: dict = {}
    traced = ntp_pairwise(groups, family, trace=trace)
    assert plain.method == traced.method == method == trace["method"]
    assert plain.jonckheere_p == traced.jonckheere_p == trace["jonckheere"]["p"]
    assert plain.direction == traced.direction == trace["jonckheere"]["direction"]
    assert plain.pairwise_p == traced.pairwise_p == trace["pairwise_p"]


def test_the_trend_trace_holds_the_numbers_the_p_value_is_made_from():
    trace: dict = {}
    result = ntp_pairwise(CASES[2][1], NONPARAMETRIC, trace=trace)
    j = trace["jonckheere"]
    assert j["j"] == sum(count for _, _, count in j["pairs"])
    assert j["mean"] == (j["n"] ** 2 - sum(n * n for n in j["ns"])) / 4
    assert j["variance"] == pytest.approx(j["term_a"] + j["term_b"] + j["term_c"])
    assert j["z"] == pytest.approx((j["j"] - j["mean"]) / math.sqrt(j["variance"]))
    assert j["ties"], "rounded values share ranks"
    assert result.jonckheere_p == pytest.approx(2 * (1 - 0.5 * (1 + math.erf(abs(j["z"]) / math.sqrt(2)))))


def test_a_williams_step_is_the_largest_average_less_the_control_over_its_standard_error():
    trace: dict = {}
    result = ntp_pairwise(CASES[0][1], PARAMETRIC, trace=trace)
    w = trace["pairwise"]
    assert w["s2"] == pytest.approx(sum(w["sums_of_squares"]) / w["df"])
    top = w["steps"][0]
    assert top["group"] == len(w["ns"]) - 1
    assert top["estimate"] == pytest.approx(max(avg for _, avg in top["candidates"]))
    n = w["ns"]
    assert top["t"] == pytest.approx((top["estimate"] - top["control"])
                                     / math.sqrt(w["s2"] * (1 / n[top["group"]] + 1 / n[0])))
    assert top["p"] == pytest.approx(min(1.0, 2 * top["one_sided"]))
    assert top["how"] == "simulation"
    # the steps stop at the first dose that is not significant
    assert [s["significant"] for s in w["steps"]][:-1] == [True] * (len(w["steps"]) - 1)
    for step in w["steps"]:
        assert result.pairwise_p[trace["doses"][step["group"]]] == step["p"]


def test_a_shirley_step_ranks_only_the_groups_still_in_the_test():
    trace: dict = {}
    ntp_pairwise(CASES[2][1], NONPARAMETRIC, trace=trace)
    steps = trace["pairwise"]["steps"]
    assert [len(s["ns"]) for s in steps] == list(range(5, 5 - len(steps), -1))
    first = steps[0]
    assert first["variance"] == pytest.approx(
        first["n"] * (first["n"] + 1) / 12 - first["tie_term"] / (12 * (first["n"] - 1)))


def test_dunnett_and_dunn_name_each_comparison():
    trace: dict = {}
    result = ntp_pairwise(CASES[1][1], PARAMETRIC, trace=trace)
    d = trace["pairwise"]
    n = d["ns"]
    for c in d["comparisons"]:
        i = c["group"]
        assert c["t"] == pytest.approx((d["means"][i] - d["means"][0])
                                       / math.sqrt(d["s2"] * (1 / n[i] + 1 / n[0])))
        assert result.pairwise_p[trace["doses"][i]] == c["p"]
    trace = {}
    ntp_pairwise(CASES[3][1], NONPARAMETRIC, trace=trace)
    for c in trace["pairwise"]["comparisons"]:
        assert c["p"] == pytest.approx(min(1.0, trace["pairwise"]["k"] * c["unadjusted"]))


def test_a_group_left_out_of_the_tests_is_named():
    groups = _groups([10, 10, 10.5, 13, 16])
    groups[30.0] = groups[30.0][:1]          # a lone survivor
    groups[100.0] = []                       # every animal died
    trace: dict = {}
    ntp_pairwise(groups, PARAMETRIC, trace=trace)
    assert trace["left_out"] == [(30.0, 1), (100.0, 0)]
    assert trace["doses"] == [0.0, 1.0, 3.0, 10.0]


def test_an_endpoint_without_a_control_is_said_not_to_be_tested():
    trace: dict = {}
    result = ntp_pairwise({1.0: [1.0, 2.0], 3.0: [2.0, 3.0]}, PARAMETRIC, trace=trace)
    assert result.method == "none" and trace["tested"] is False


def test_one_treatment_group_is_referred_to_the_exact_distribution():
    trace: dict = {}
    ntp_stats.williams([np.array([1.0, 2.0, 3.0]), np.array([4.0, 5.0, 6.5])], "UP", trace=trace)
    assert trace["steps"][0]["how"] == "student_t"
    trace = {}
    ntp_stats.shirley([np.array([1.0, 2.0, 3.0]), np.array([4.0, 5.0, 6.5])], "UP", trace=trace)
    assert trace["steps"][0]["how"] == "normal"
