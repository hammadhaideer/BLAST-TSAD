#!/usr/bin/env python3
"""Exploratory CPU comparison of bounded-latency LOO attribution on U237.

U237 has already been used for BLAST development and delay selection. Results
from this script are exploratory only and cannot independently validate a
new method. M70 is deliberately not accessed by this runner.
"""

from __future__ import annotations

import argparse
import json
import time
import zipfile
from pathlib import Path

import numpy as np

from blast.core import scalar_endpoint_score
from blast.data import load_cohort, read_features_label_free, read_labels
from blast.loo_attribution import bounded_latency_loo_variance_attribution
from blast.metrics import official_vus_pr, paired_summary
from blast.provenance import TSB_AD_U_SHA256, U237_COHORT_SHA256, require_sha256

WINDOW = 256
COMMON_START = 767
BLAST_DELAY = 32
CENTER_DELAYS = (127, 128)
MAX_DELAY = max(CENTER_DELAYS)
METHODS = (
    "endpoint_d0",
    "blast_fixed_d32",
    "future_mean_d32",
    "center_assignment_d127",
    "center_assignment_d128",
    "loo_variance_d32",
)


def future_mean_scores(endpoint: np.ndarray, delay: int) -> np.ndarray:
    """Return the mean endpoint score over t,...,t+delay."""
    q = np.asarray(endpoint, dtype=np.float64).reshape(-1)
    if delay < 0 or delay >= len(q):
        raise ValueError("invalid delay")
    # Endpoint scores have a warm-up NaN prefix. Those entries are outside
    # the evaluation support, but must be replaced before cumulative sums.
    q_finite = np.where(np.isfinite(q), q, 0.0)
    cumulative = np.concatenate(
        ([0.0], np.cumsum(q_finite, dtype=np.float64))
    )
    out = np.full(len(q), np.nan, dtype=np.float64)
    t = np.arange(0, len(q) - delay, dtype=np.int64)
    out[t] = (
        cumulative[t + delay + 1] - cumulative[t]
    ) / float(delay + 1)
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="data/tsb_ad/TSB-AD-U.zip")
    parser.add_argument(
        "--cohort",
        default="configs/rangerank_tsbad_confirmatory_237.txt",
    )
    parser.add_argument(
        "--out",
        default="results/loo_attribution_pilot_u237/summary.json",
    )
    args = parser.parse_args()

    started = time.perf_counter()
    data_sha = require_sha256(args.data, TSB_AD_U_SHA256, "TSB-AD-U archive")
    cohort_sha = require_sha256(
        args.cohort, U237_COHORT_SHA256, "U237 cohort"
    )
    cohort = load_cohort(args.cohort)
    if len(cohort) != 237:
        raise RuntimeError(f"expected 237 U237 members, found {len(cohort)}")

    per_method: dict[str, list[float]] = {name: [] for name in METHODS}
    with zipfile.ZipFile(args.data) as archive:
        for name in cohort:
            # Generate every score before opening this series' labels.
            x, _ = read_features_label_free(archive, "TSB-AD-U", name)
            if x.shape[1] != 1:
                raise RuntimeError(f"{name}: U237 member is not univariate")
            values = x[:, 0]
            endpoint = scalar_endpoint_score(values, WINDOW)
            loo, loo_valid, _ = bounded_latency_loo_variance_attribution(
                values, window=WINDOW, delay=BLAST_DELAY
            )
            future_mean = future_mean_scores(endpoint, BLAST_DELAY)

            labels = read_labels(archive, "TSB-AD-U", name)
            if len(labels) != len(values):
                raise RuntimeError(f"{name}: feature/label length mismatch")
            if len(values) <= COMMON_START + MAX_DELAY:
                raise RuntimeError(f"{name}: series too short for common support")

            # All methods share support through the last valid d=128 center
            # assignment. W=256 has two equally central integer positions.
            stop = len(values) - MAX_DELAY
            y = labels[COMMON_START:stop]
            score_arrays = {
                "endpoint_d0": endpoint[COMMON_START:stop],
                "blast_fixed_d32": endpoint[
                    COMMON_START + BLAST_DELAY : stop + BLAST_DELAY
                ],
                "future_mean_d32": future_mean[COMMON_START:stop],
                "center_assignment_d127": endpoint[
                    COMMON_START + CENTER_DELAYS[0] : stop + CENTER_DELAYS[0]
                ],
                "center_assignment_d128": endpoint[
                    COMMON_START + CENTER_DELAYS[1] : stop + CENTER_DELAYS[1]
                ],
                "loo_variance_d32": loo[COMMON_START:stop],
            }
            if not np.all(loo_valid[COMMON_START:stop]):
                raise RuntimeError(f"{name}: LOO score support is incomplete")

            for method, scores in score_arrays.items():
                if len(scores) != len(y) or not np.all(np.isfinite(scores)):
                    raise RuntimeError(
                        f"{name}: invalid or non-finite scores for {method}"
                    )
                per_method[method].append(official_vus_pr(y, scores))

    baseline = np.asarray(per_method["endpoint_d0"], dtype=np.float64)
    summary: dict[str, object] = {
        "status": "EXPLORATORY_CPU_PILOT_COMPLETE",
        "warning": (
            "U237 has already been used for BLAST development and delay "
            "selection. This is not independent validation. M70 was not read."
        ),
        "series": len(cohort),
        "window": WINDOW,
        "common_start_zero_based": COMMON_START,
        "common_end_exclusive_rule": f"length - {MAX_DELAY}",
        "common_support_max_delay": MAX_DELAY,
        "center_assignment_integer_delays": list(CENTER_DELAYS),
        "loo_delay": BLAST_DELAY,
        "metric": "official VUS-PR (pinned repository implementation)",
        "provenance": {
            "data_sha256": data_sha,
            "cohort_sha256": cohort_sha,
        },
        "methods": {},
    }

    method_results: dict[str, dict[str, object]] = {}
    for method in METHODS:
        values = np.asarray(per_method[method], dtype=np.float64)
        row: dict[str, object] = {
            "macro_vus_pr": float(values.mean()),
            "per_series_values": values.tolist(),
        }
        if method != "endpoint_d0":
            row["gain_vs_endpoint_d0"] = float(values.mean() - baseline.mean())
            row["paired_vs_endpoint_d0"] = paired_summary(values, baseline)
        if method == "loo_variance_d32":
            for control in (
                "blast_fixed_d32",
                "future_mean_d32",
                "center_assignment_d127",
                "center_assignment_d128",
            ):
                control_values = np.asarray(per_method[control], dtype=np.float64)
                row[f"paired_vs_{control}"] = paired_summary(
                    values, control_values
                )
        method_results[method] = row

    summary["methods"] = method_results
    summary["elapsed_seconds"] = float(time.perf_counter() - started)

    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
