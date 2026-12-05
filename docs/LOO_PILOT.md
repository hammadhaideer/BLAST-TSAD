# Exploratory bounded-latency LOO attribution pilot

**Status: research candidate; not part of BLAST v1.0.2 and not a novelty claim.**

This branch keeps the submitted BLAST implementation and frozen protocol unchanged. It adds a CPU-only candidate for testing whether detector-native point contributions improve temporal localization beyond assigning or smoothing endpoint scores.

## 1. Candidate definition

For a complete trailing window I_e = {e-W+1,...,e}, define

\[
\bar{x}_e = \frac{1}{W}\sum_{i\in I_e}x_i,\qquad
S_e = \sum_{i\in I_e}(x_i-\bar{x}_e)^2,\qquad
v_e = \frac{S_e}{W-1}.
\]

For timestamp t in I_e, let v_{e,-t} be the sample variance after deleting x_t from that window. The exact signed leave-one-out effect is

\[
\Delta_{t,e}=v_e-v_{e,-t}
=\frac{W(x_t-\bar{x}_e)^2-S_e}{(W-1)(W-2)}.
\]

The sign has a direct counterfactual interpretation:

- \(\Delta_{t,e}>0\): including x_t increases the window variance;
- \(\Delta_{t,e}<0\): including x_t decreases it;
- \(\Delta_{t,e}=0\): deletion leaves the sample variance unchanged.

For every complete window,

\[
\sum_{t\in I_e}\Delta_{t,e}=0.
\]

This is a signed leave-one-out effect, not a Shapley value, an additive decomposition of the standard-deviation score, or a physical causal explanation.

For an event timestamp t and fixed delay budget B<W, define

\[
A_B(t)=\frac{1}{B+1}\sum_{\delta=0}^{B}\Delta_{t,t+\delta}.
\]

Each endpoint window contains x_t, and the last contributing endpoint is t+B. The score is therefore released at

\[
r_B(t)=t+B.
\]

The first implementation is univariate and uses W=256, B=32, matching the primary BLAST operating point. Uniform weights are fixed; no weight or delay tuning is performed.

## 2. Why this is worth a cheap test

The frozen BLAST method assigns the complete endpoint score q_{t+B} to timestamp t. This candidate instead asks how much the individual observation changes the variance score in each available overlapping window. It therefore tests a different hypothesis: whether point-level counterfactual effects localize anomalies better than fixed score reassignment.

The computation uses rolling sums and sums of squares plus B+1 vectorized passes. Its cost is O(N(B+1)) per series and it requires no GPU or model training.

## 3. Mandatory controls

Run the CPU pilot from the repository root:

\`\`\`bash
python scripts/pilot_loo_attribution_u237.py
\`\`\`

The runner verifies the frozen U237 data and cohort hashes and compares, on identical temporal support:

1. endpoint assignment q_t (d=0);
2. frozen BLAST shift q_{t+32};
3. simple future smoothing, the mean of q_t through q_{t+32};
4. center assignment q_{t+127};
5. center assignment q_{t+128};
6. bounded-latency LOO variance attribution A_32(t).

W=256 is even, so the two central integer timestamp conventions are 127 and 128 samples before the endpoint. Both are included rather than silently choosing one. All methods are evaluated after truncating the last 128 positions, so they share the same temporal support.

The future-mean control is essential: otherwise an apparent gain could come from smoothing rather than point attribution. The JSON output includes per-series VUS-PR, macro gains, paired statistics against endpoint assignment, and pairwise LOO comparisons against fixed BLAST, future smoothing, and both center conventions.

Use the same W=256 endpoint stream, labels, VUS-PR implementation, and per-series paired analysis. The primary comparison uses official VUS-PR. Report AP and AUROC as secondary metrics in a later extension, and record CPU time and peak memory if the candidate survives this first screen.

## 4. Interpretation and stop conditions

This is only a candidate. A U237 result is exploratory because U237 has already been used in BLAST development and delay selection. It cannot serve as independent confirmation of a newly selected method. M70 must not be reused as fresh confirmation for this new candidate.

Stop if any of the following occurs:

- the exact deletion identity or zero-sum property fails;
- the method's timestamp score changes when observations after its declared release time are modified;
- the LOO method fails to improve over both the frozen fixed-delay BLAST score and the simple future-mean control;
- the LOO method does not show a consistent paired advantage over the two center-assignment conventions;
- the gain is confined to one anomaly family or disappears under common support;
- the method's compute or numerical behavior is not acceptable.

Even if it passes, the next stage requires a genuinely unexposed external cohort and a fresh literature check against RPE, TimeInf, anomaly-score Shapley methods, and online event-attribution methods. No claim of novelty or generalization follows from the U237 pilot.

## 5. Closest literature and the novelty boundary

- **RPE (Rahmani, Deoras, and Callot, 2022):** this is the closest detector-level overlap. RPE already performs online, timestamp-level anomaly extraction from univariate sliding windows and is explicitly designed to tolerate multiple anomalous observations in a window. It learns a low-rank background subspace from a training history, then uses a robust projection to estimate the current point's residual. The paper states that the current timestamp can be assessed from past observations without an attribution delay. Consequently, this branch must not claim to be the first method for timestamp-level localization, online point extraction, or robustness to contaminated windows. The narrower question here is whether exact leave-one-out effects of a fixed rolling-variance score add useful attribution under an explicit per-timestamp release budget.
- **TimeInf (Zhang et al., ICLR 2025):** influence-based contribution estimates for individual time points in forecasting models while preserving temporal structure. Its target is model-prediction/data contribution, rather than the fixed rolling-variance score used here.
- **On Anomaly Interpretation via Shapley Values (Takeishi and Kawahara, 2020; later TMLR version titled A Characteristic Function for Shapley-Value-Based Attribution of Anomaly Scores):** Shapley-based interpretation of anomaly scores, mainly feature attribution. This rules out presenting generic anomaly-score attribution as new.
- **Incremental Delta-Shapley (2026):** incremental predicate-level Shapley attribution for sliding-window aggregates including variance. This makes generic incremental sliding-window Shapley an unsafe novelty claim.
- **DAMP / Matrix Profile XXIV (Lu et al., KDD 2022):** a streaming subsequence-discord detector with explicit lookahead considerations. It is a useful streaming context baseline, but its detection target differs from timestamp attribution of the fixed rolling-variance stream.

References and links:

- RPE: https://arxiv.org/abs/2205.15548
- TimeInf: https://openreview.net/pdf?id=Vz0CWFMPUe
- On Anomaly Interpretation via Shapley Values: https://arxiv.org/abs/2004.04464
- DAMP / Matrix Profile XXIV: https://doi.org/10.1145/3534678.3539271

**Decision rule:** this branch is a falsification-oriented pilot, not a replacement for the submitted paper. Keep main and the frozen ICASSP 2027 protocol untouched.
