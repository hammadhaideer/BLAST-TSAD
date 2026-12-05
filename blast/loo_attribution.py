"""Bounded-latency leave-one-out attribution for rolling variance.

This is an experimental, univariate research candidate. It does not alter the
frozen BLAST v1.0.2 implementation or its submitted protocol.

For a length-W window ending at e, let s_e^2 be its sample variance and
s_{e,-t}^2 the sample variance after deleting timestamp t. The signed
leave-one-out effect is

    delta[t,e] = s_e^2 - s_{e,-t}^2
               = (W * (x_t - mean_e)^2 - SSE_e)
                 / ((W - 1) * (W - 2)).

A positive value means that including x_t increases the window variance;
a negative value means that it decreases it. For each complete window, the
signed effects sum to zero.

For a timestamp t and delay budget B, the returned score averages its effects
over endpoint windows e=t,...,t+B. It is released at t+B. This is a
counterfactual influence score for the rolling-variance detector, not a claim
of physical or causal root cause.
"""

from __future__ import annotations

import numpy as np


def leave_one_out_sample_variance_effect(window_values: np.ndarray) -> np.ndarray:
    """Return exact signed deletion effects for every point in one window.

    Entry i is the full sample variance minus the sample variance after
    deleting observation i. The window must contain at least three finite
    observations.
    """

    x = np.asarray(window_values, dtype=np.float64)
    if x.ndim != 1:
        raise ValueError("window_values must be one-dimensional")
    n = x.size
    if n < 3:
        raise ValueError("window must contain at least three observations")
    if not np.all(np.isfinite(x)):
        raise ValueError("window_values contains non-finite values")

    mean = float(np.mean(x))
    residual = x - mean
    sse = float(np.dot(residual, residual))
    return (n * residual * residual - sse) / float((n - 1) * (n - 2))


def bounded_latency_loo_variance_attribution(
    x: np.ndarray,
    window: int = 256,
    delay: int = 32,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute signed LOO-variance attribution under a fixed delay budget.

    For each event timestamp t, this averages the exact leave-one-out effects
    from all causal trailing windows ending at t through t+delay. The score
    for t is therefore available no later than t+delay.

    Only timestamps with a complete trailing window and the full declared
    delay budget are marked valid. Invalid scores are NaN and release indices
    are -1. The function is deliberately univariate for the first CPU pilot.

    Returns:
        scores: length-N array; signed attribution scores on valid support.
        valid: length-N Boolean validity mask.
        release_index: length-N array; t+delay on valid support, else -1.

    Complexity is O(N * (delay + 1)) time and O(N) memory. With a fixed
    small delay budget, the method is linear in series length.
    """

    values = np.asarray(x, dtype=np.float64)
    if values.ndim != 1:
        raise ValueError("x must be a one-dimensional univariate series")
    if not np.all(np.isfinite(values)):
        raise ValueError("x contains non-finite values")
    if window < 3:
        raise ValueError("window must be at least 3")
    if delay < 0 or delay >= window:
        raise ValueError("delay must satisfy 0 <= delay < window")

    n = values.size
    if n < window + delay:
        raise ValueError("series is too short for a complete window and delay")

    # The prefix-sum calculation matches the rolling-moment convention used
    # by the frozen BLAST reference implementation.
    cumulative = np.concatenate(([0.0], np.cumsum(values, dtype=np.float64)))
    cumulative_sq = np.concatenate(
        ([0.0], np.cumsum(values * values, dtype=np.float64))
    )
    sums = cumulative[window:] - cumulative[:-window]
    sums_sq = cumulative_sq[window:] - cumulative_sq[:-window]
    means = sums / float(window)
    sse = sums_sq - (sums * sums) / float(window)
    sse = np.maximum(sse, 0.0)

    # Every scored timestamp has all B+1 endpoint windows available.
    event_indices = np.arange(window - 1, n - delay, dtype=np.int64)
    accumulated = np.zeros(event_indices.size, dtype=np.float64)
    denominator = float((window - 1) * (window - 2))

    for offset in range(delay + 1):
        endpoint_indices = event_indices + offset
        stat_indices = endpoint_indices - (window - 1)
        residual = values[event_indices] - means[stat_indices]
        effect = (
            window * residual * residual - sse[stat_indices]
        ) / denominator
        accumulated += effect

    scores = np.full(n, np.nan, dtype=np.float64)
    valid = np.zeros(n, dtype=bool)
    release_index = np.full(n, -1, dtype=np.int64)

    scores[event_indices] = accumulated / float(delay + 1)
    valid[event_indices] = True
    release_index[event_indices] = event_indices + delay

    if not np.all(np.isfinite(scores[valid])):
        raise FloatingPointError("attribution produced non-finite valid scores")

    return scores, valid, release_index
