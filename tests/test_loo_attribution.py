import numpy as np
import pytest

from blast.loo_attribution import (
    bounded_latency_loo_variance_attribution,
    leave_one_out_sample_variance_effect,
)


def test_leave_one_out_effect_matches_direct_deletion():
    rng = np.random.default_rng(20261206)
    x = rng.normal(size=17)
    got = leave_one_out_sample_variance_effect(x)
    full_var = np.var(x, ddof=1)
    expected = np.array(
        [full_var - np.var(np.delete(x, i), ddof=1) for i in range(len(x))]
    )
    np.testing.assert_allclose(got, expected, rtol=1e-11, atol=1e-12)


def test_leave_one_out_effects_sum_to_zero():
    rng = np.random.default_rng(17)
    x = rng.normal(size=31)
    effects = leave_one_out_sample_variance_effect(x)
    assert abs(float(effects.sum())) < 1e-12


def test_delay_zero_matches_last_point_effect_in_each_trailing_window():
    rng = np.random.default_rng(3)
    x = rng.normal(size=50)
    window = 9
    scores, valid, release = bounded_latency_loo_variance_attribution(
        x, window=window, delay=0
    )
    assert np.flatnonzero(valid).tolist() == list(range(window - 1, len(x)))
    for t in np.flatnonzero(valid):
        expected = leave_one_out_sample_variance_effect(
            x[t - window + 1 : t + 1]
        )[-1]
        assert scores[t] == pytest.approx(expected, rel=1e-11, abs=1e-12)
        assert release[t] == t


def test_valid_support_and_release_time_are_exact():
    x = np.random.default_rng(4).normal(size=100)
    window, delay = 16, 5
    scores, valid, release = bounded_latency_loo_variance_attribution(
        x, window=window, delay=delay
    )
    expected = np.zeros(len(x), dtype=bool)
    expected[window - 1 : len(x) - delay] = True
    np.testing.assert_array_equal(valid, expected)
    np.testing.assert_array_equal(release[valid], np.flatnonzero(valid) + delay)
    assert np.isnan(scores[~valid]).all()
    assert np.isfinite(scores[valid]).all()


def test_future_observations_after_release_do_not_change_timestamp_score():
    rng = np.random.default_rng(5)
    x = rng.normal(size=120)
    window, delay, t = 20, 7, 45
    original, valid, _ = bounded_latency_loo_variance_attribution(
        x, window=window, delay=delay
    )
    changed = x.copy()
    changed[t + delay + 1 :] += rng.normal(
        loc=100.0,
        scale=10.0,
        size=len(x) - t - delay - 1,
    )
    revised, _, _ = bounded_latency_loo_variance_attribution(
        changed, window=window, delay=delay
    )
    assert valid[t]
    assert revised[t] == pytest.approx(original[t], rel=1e-12, abs=1e-12)


def test_isolated_spike_has_positive_loo_attribution():
    x = np.zeros(60, dtype=np.float64)
    x[30] = 20.0
    scores, valid, _ = bounded_latency_loo_variance_attribution(
        x, window=12, delay=4
    )
    assert valid[30]
    assert scores[30] > 0.0


def test_constant_series_has_zero_attribution():
    x = np.full(80, 4.0)
    scores, valid, _ = bounded_latency_loo_variance_attribution(
        x, window=16, delay=5
    )
    np.testing.assert_allclose(scores[valid], 0.0, atol=1e-12)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"window": 2, "delay": 0},
        {"window": 8, "delay": -1},
        {"window": 8, "delay": 8},
    ],
)
def test_invalid_parameters_are_rejected(kwargs):
    with pytest.raises(ValueError):
        bounded_latency_loo_variance_attribution(np.arange(40.0), **kwargs)


def test_multivariate_input_is_rejected_in_first_pilot():
    with pytest.raises(ValueError):
        bounded_latency_loo_variance_attribution(np.ones((40, 2)), window=8, delay=2)
