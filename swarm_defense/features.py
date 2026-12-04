"""Feature extraction for session level and graph level defence signals.

Five families of evidence are produced.

Family A is structural and comes from a single session: asset mix, HTTP error
mix, request depth per page, page fan-out and back navigation rate.

Family B is the temporal shape of a single session: entropy of the relative
inter-arrival distribution, coefficient of variation of the inter-arrivals and
lag-1 autocorrelation of the inter-arrival process.  The entropy is computed on
inter-arrivals expressed relatively to the session mean, so a fast human and a
slow human produce the same value and the measurement cannot be used to punish
an unusual browsing speed.

Family C1 is the temporal concentration of a group: number of sessions of the
same attribution cohort observed inside a sliding window, entropy of the
inter-session gaps and coefficient of variation of the session sizes.

Family C2 is the cross-session fingerprint: cross-correlation of the timing
profile of neighbouring sessions inside the same cohort.

Family D carries transport level impossibility signals: missing browser headers
and timer quantisation.  Every rate based measurement of family D is only
trusted when enough requests support it, so a single missing header can never
be used as evidence.

The graph features are computed with a sliding window over the session start
timestamps and binary searches inside every cohort, so the total cost is
O(n log n) and the computation is incremental: a session is only compared with
sessions that are already inside its own temporal window.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Sequence, Tuple

import numpy as np

from .config import DetectionConfig
from .traffic import TrafficDataset

FEATURE_NAMES: Tuple[str, ...] = (
    "n_requests",
    "n_valid_dt",
    "duration_s",
    "requests_per_second",
    "asset_ratio",
    "error_rate",
    "unique_pages",
    "requests_per_page",
    "page_fanout",
    "back_nav_rate",
    "dt_log_entropy",
    "dt_cv",
    "dt_lag1_autocorr",
    "pause_ratio",
    "total_bytes",
    "max_response_bytes",
    "no_accept_language_rate",
    "no_accept_language_count",
    "no_cookie_rate",
    "no_cookie_count",
    "timer_grid_share",
    "timer_grid_count",
    "coord_density",
    "coord_profile_corr",
    "coord_gap_entropy",
    "coord_tight_gap_ratio",
    "coord_rate_cv",
)

RELATIVE_ENTROPY_BINS = 8
RELATIVE_ENTROPY_OFFSET = 3.0


@dataclass
class FeatureTable:
    """Dense per-session feature matrix.

    Every entry of ``values`` is a float64 vector of length ``n_sessions``.
    Undefined quantities are represented by NaN and are replaced by the human
    training median during normalisation, so that a missing measurement can
    never contribute evidence against a session.
    """

    values: Dict[str, np.ndarray]

    def __getitem__(self, name: str) -> np.ndarray:
        """Return the feature vector stored under ``name``."""
        return self.values[name]

    def __contains__(self, name: str) -> bool:
        """Return whether the feature ``name`` exists in the table."""
        return name in self.values

    def names(self) -> Tuple[str, ...]:
        """Return the sorted tuple of available feature names."""
        return tuple(sorted(self.values))

    def matrix(self, names: Sequence[str]) -> np.ndarray:
        """Return the features ``names`` stacked as a two dimensional array."""
        return np.column_stack([self.values[name] for name in names])


def _safe_divide(numerator: np.ndarray, denominator: np.ndarray) -> np.ndarray:
    """Divide elementwise and return NaN where the denominator is zero."""
    out = np.full(numerator.shape, np.nan, dtype=np.float64)
    valid = denominator > 0
    out[valid] = numerator[valid] / denominator[valid]
    return out


def _entropy(histogram: np.ndarray) -> np.ndarray:
    """Return the Shannon entropy in bits of every row of a histogram."""
    total = histogram.sum(axis=1)
    safe_total = np.where(total > 0, total, 1.0)
    probabilities = histogram / safe_total[:, None]
    with np.errstate(divide="ignore", invalid="ignore"):
        terms = np.where(
            probabilities > 0, probabilities * np.log2(np.maximum(probabilities, 1e-12)), 0.0
        )
    entropy = -terms.sum(axis=1)
    return np.where(total > 0, entropy, np.nan)


def _timing_profiles(
    dataset: TrafficDataset, config: DetectionConfig
) -> Tuple[np.ndarray, np.ndarray]:
    """Build the normalised timing profile of every session.

    The profile is the log inter-arrival sequence of the session, centred and
    scaled per session, truncated to the first ``profile_length`` samples.  Two
    sessions that replay the same timing template produce highly correlated
    profiles, while two independent human sessions produce uncorrelated ones.
    """
    length = config.profile_length
    offsets = dataset.request_offsets
    counts = dataset.session_requests
    dt = dataset.request_dt
    positions = offsets[:-1, None] + np.arange(length, dtype=np.int64)[None, :]
    valid = positions < (offsets[:-1] + counts)[:, None]
    clipped = np.clip(positions, 0, dt.shape[0] - 1)
    values = dt[clipped]
    valid = valid & (values > 0)
    logged = np.where(valid, np.log(np.maximum(values, 1e-9)), 0.0)
    n_valid = valid.sum(axis=1)
    mean = logged.sum(axis=1) / np.maximum(n_valid, 1)
    centered = np.where(valid, logged - mean[:, None], 0.0)
    deviation = np.sqrt((centered**2).sum(axis=1) / np.maximum(n_valid, 1))
    usable = (n_valid >= config.min_profile_samples) & (deviation > 1e-9)
    scale = np.where(usable, deviation, 1.0)[:, None]
    profile = (centered / scale).astype(np.float32)
    return profile, valid & usable[:, None]


def _coordination_features(
    dataset: TrafficDataset, config: DetectionConfig
) -> Dict[str, np.ndarray]:
    """Compute the group level features with a sliding window over start times.

    Sessions are grouped by attribution cohort, sorted by start time and then
    processed independently.  For every session the window is located with two
    binary searches, the session sizes inside the window are aggregated with
    prefix sums and the nearest neighbours are selected among the candidates of
    both sides of the window.
    """
    n_sessions = dataset.n_sessions
    start = dataset.session_start
    cohort = dataset.session_cohort
    sizes = dataset.session_requests.astype(np.float64)
    order = np.lexsort((start, cohort))
    cohort_sorted = cohort[order]
    start_sorted = start[order]
    sizes_sorted = sizes[order]

    new_cohort = np.empty(n_sessions, dtype=bool)
    new_cohort[0] = True
    new_cohort[1:] = cohort_sorted[1:] != cohort_sorted[:-1]
    cohort_starts = np.flatnonzero(new_cohort)
    cohort_ends = np.append(cohort_starts[1:], n_sessions)

    window = config.coordination_window_seconds
    neighbours = config.neighbour_count
    candidates_per_side = config.candidate_multiplier * neighbours

    density = np.zeros(n_sessions, dtype=np.float64)
    rate_cv = np.full(n_sessions, np.nan, dtype=np.float64)
    gap_entropy = np.full(n_sessions, np.nan, dtype=np.float64)
    tight_gap_ratio = np.full(n_sessions, np.nan, dtype=np.float64)
    neighbour_index = np.full((n_sessions, neighbours), -1, dtype=np.int64)

    for begin, end in zip(cohort_starts, cohort_ends):
        times = start_sorted[begin:end]
        counts = sizes_sorted[begin:end]
        original = order[begin:end]
        m = times.shape[0]
        if m == 1:
            density[original] = 1.0
            continue
        low = np.searchsorted(times, times - window, side="left")
        high = np.searchsorted(times, times + window, side="right")
        density[original] = (high - low).astype(np.float64)

        positions = np.arange(m)
        half = config.cohort_window // 2
        window_low = np.maximum(positions - half, 0)
        window_high = np.minimum(positions + half + 1, m)
        window_size = (window_high - window_low).astype(np.float64)
        cumulative = np.concatenate(([0.0], np.cumsum(counts)))
        cumulative_sq = np.concatenate(([0.0], np.cumsum(counts**2)))
        total = cumulative[window_high] - cumulative[window_low]
        total_sq = cumulative_sq[window_high] - cumulative_sq[window_low]
        mean = total / window_size
        variance = np.maximum(total_sq / window_size - mean**2, 0.0)
        coefficient = np.sqrt(variance) / np.maximum(mean, 1e-9)
        rate_cv[original] = np.where(window_size >= 3, coefficient, np.nan)

        gaps = np.diff(times)
        if gaps.shape[0] >= 4:
            gap_half = config.gap_window // 2
            rows = np.arange(m)[:, None]
            gap_index = rows - gap_half + np.arange(config.gap_window, dtype=np.int64)[None, :]
            valid_gap = (gap_index >= 0) & (gap_index <= gaps.shape[0] - 1)
            clipped_gap = np.clip(gap_index, 0, gaps.shape[0] - 1)
            gap_values = gaps[clipped_gap]
            bins = np.clip(
                np.floor(np.log2(np.maximum(gap_values, 1e-9))).astype(np.int64),
                0,
                config.gap_entropy_bins - 1,
            )
            flat_rows = np.repeat(rows.ravel(), config.gap_window)
            flat = flat_rows * config.gap_entropy_bins + bins.ravel()
            histogram = np.bincount(
                flat[valid_gap.ravel()], minlength=m * config.gap_entropy_bins
            ).reshape(m, config.gap_entropy_bins)
            entropy = _entropy(histogram)
            observed = valid_gap.sum(axis=1)
            enough = observed >= 4
            gap_entropy[original] = np.where(enough, entropy, np.nan)
            tight = (gap_values < 5.0) & valid_gap
            tight_count = tight.sum(axis=1)
            tight_gap_ratio[original] = np.where(
                enough, tight_count / np.maximum(observed, 1), np.nan
            )

        left_start = np.maximum(low, positions - candidates_per_side)
        left = left_start[:, None] + np.arange(candidates_per_side, dtype=np.int64)[None, :]
        left_valid = left < positions[:, None]
        right = (positions[:, None] + 1) + np.arange(candidates_per_side, dtype=np.int64)[None, :]
        right_valid = right < high[:, None]
        candidates = np.concatenate([left, right], axis=1)
        valid_candidate = np.concatenate([left_valid, right_valid], axis=1)
        clipped_candidates = np.clip(candidates, 0, m - 1)
        distance = np.abs(times[clipped_candidates] - times[:, None])
        distance = np.where(valid_candidate, distance, np.inf)
        take = min(neighbours, candidates.shape[1])
        selected = np.argpartition(distance, take - 1, axis=1)[:, :take]
        chosen = np.take_along_axis(clipped_candidates, selected, axis=1)
        chosen_valid = np.take_along_axis(valid_candidate, selected, axis=1)
        global_index = np.where(chosen_valid, order[chosen + begin], -1)
        neighbour_index[original, :take] = global_index

    return {
        "coord_density": density,
        "coord_gap_entropy": gap_entropy,
        "coord_tight_gap_ratio": tight_gap_ratio,
        "coord_rate_cv": rate_cv,
        "_neighbour_index": neighbour_index,
    }


def _profile_correlation(
    dataset: TrafficDataset, config: DetectionConfig, neighbour_index: np.ndarray
) -> np.ndarray:
    """Return the timing fingerprint agreement of every session.

    The agreement is the mean of the three strongest correlations with the
    neighbours of the session inside the same cohort.  Using the mean of the
    best matches instead of the single best match keeps the measurement stable
    when two independent human sessions happen to look alike by chance.
    """
    n_sessions = dataset.n_sessions
    profile, profile_valid = _timing_profiles(dataset, config)
    profile64 = profile.astype(np.float64)
    correlations = np.zeros((n_sessions, neighbour_index.shape[1]), dtype=np.float64)
    for slot in range(neighbour_index.shape[1]):
        peer = neighbour_index[:, slot]
        has_peer = peer >= 0
        safe = np.where(has_peer, peer, 0)
        peer_profile = profile64[safe]
        peer_mask = profile_valid[safe] & has_peer[:, None]
        joint = profile_valid & peer_mask
        joint64 = joint.astype(np.float64)
        n_eff = joint64.sum(axis=1)
        safe_n = np.maximum(n_eff, 1.0)
        sum_x = (joint64 * profile64).sum(axis=1)
        sum_y = (joint64 * peer_profile).sum(axis=1)
        sum_xy = (joint64 * profile64 * peer_profile).sum(axis=1)
        sum_xx = (joint64 * profile64 * profile64).sum(axis=1)
        sum_yy = (joint64 * peer_profile * peer_profile).sum(axis=1)
        covariance = sum_xy - sum_x * sum_y / safe_n
        variance_x = np.maximum(sum_xx - sum_x * sum_x / safe_n, 0.0)
        variance_y = np.maximum(sum_yy - sum_y * sum_y / safe_n, 0.0)
        denominator = np.sqrt(variance_x * variance_y)
        with np.errstate(divide="ignore", invalid="ignore"):
            correlation = np.where(
                denominator > 1e-12, covariance / np.maximum(denominator, 1e-12), 0.0
            )
        correlation = np.where(n_eff >= config.min_profile_samples, correlation, 0.0)
        correlations[:, slot] = correlation
    best = np.partition(correlations, -config.fingerprint_top, axis=1)[:, -config.fingerprint_top:]
    return best.mean(axis=1)


def extract_features(dataset: TrafficDataset, config: DetectionConfig) -> FeatureTable:
    """Extract the full feature table of a traffic dataset."""
    n_sessions = dataset.n_sessions
    counts = dataset.session_requests.astype(np.int64)
    offsets = dataset.request_offsets
    index = dataset.request_session.astype(np.int64)
    dt = dataset.request_dt
    timestamps = dataset.request_time
    status = dataset.request_status
    payload = dataset.request_bytes.astype(np.float64)

    valid_dt = dt > 0
    valid_weight = valid_dt.astype(np.float64)
    n_valid = np.bincount(index, weights=valid_weight, minlength=n_sessions)

    duration = (
        np.maximum.reduceat(timestamps, offsets[:-1])
        - np.minimum.reduceat(timestamps, offsets[:-1])
    )
    requests_per_second = _safe_divide(counts.astype(np.float64), duration)

    asset_count = np.bincount(
        index, weights=dataset.request_asset.astype(np.float64), minlength=n_sessions
    )
    error_count = np.bincount(
        index, weights=(status != 200).astype(np.float64), minlength=n_sessions
    )
    asset_ratio = _safe_divide(asset_count, counts)
    error_rate = _safe_divide(error_count, counts)

    total_bytes = np.bincount(index, weights=payload, minlength=n_sessions)
    max_bytes = np.maximum.reduceat(dataset.request_bytes, offsets[:-1]).astype(np.float64)

    missing_language = np.bincount(
        index, weights=(~dataset.request_accept_language).astype(np.float64), minlength=n_sessions
    )
    missing_cookie = np.bincount(
        index, weights=(~dataset.request_cookie).astype(np.float64), minlength=n_sessions
    )
    raw_language_rate = _safe_divide(missing_language, counts)
    raw_cookie_rate = _safe_divide(missing_cookie, counts)
    enough_requests = counts >= config.min_rate_requests
    no_accept_language_rate = np.where(
        (missing_language >= config.min_missing_count) & enough_requests,
        raw_language_rate,
        np.nan,
    )
    no_cookie_rate = np.where(
        (missing_cookie >= config.min_missing_count) & enough_requests,
        raw_cookie_rate,
        np.nan,
    )

    milliseconds = dt * 1000.0
    grid_hits = (np.abs(milliseconds / 10.0 - np.rint(milliseconds / 10.0)) < 1e-6) & valid_dt
    grid_weight = grid_hits.astype(np.float64)
    timer_grid_count = np.bincount(index, weights=grid_weight, minlength=n_sessions)
    timer_grid_share = _safe_divide(timer_grid_count, n_valid)
    timer_grid_share = np.where(
        (timer_grid_count >= config.min_grid_count) & (n_valid >= config.min_grid_count),
        timer_grid_share,
        np.nan,
    )

    page_key = index * 1_000_000 + dataset.request_page
    unique_keys = np.unique(page_key)
    unique_pages = np.bincount(unique_keys // 1_000_000, minlength=n_sessions).astype(np.float64)
    requests_per_page = _safe_divide(counts.astype(np.float64), unique_pages)
    page_fanout = _safe_divide(unique_pages, counts.astype(np.float64))

    page_delta = np.diff(dataset.request_page)
    same_session = index[1:] == index[:-1]
    backward = same_session & (page_delta < 0)
    backward_count = np.bincount(index[1:][backward], minlength=n_sessions)
    back_nav_rate = _safe_divide(
        backward_count.astype(np.float64), (counts - 1).astype(np.float64)
    )

    logged = np.where(valid_dt, np.log(np.maximum(dt, 1e-9)), 0.0)
    sum_log = np.bincount(index, weights=logged, minlength=n_sessions)
    mean_log = _safe_divide(sum_log, n_valid)

    relative = np.where(valid_dt, logged - np.nan_to_num(mean_log[index]), 0.0)
    relative_bins = np.clip(
        np.floor(relative + RELATIVE_ENTROPY_OFFSET).astype(np.int64),
        0,
        RELATIVE_ENTROPY_BINS - 1,
    )
    relative_bins = np.where(valid_dt, relative_bins, 0)
    histogram = np.bincount(
        index * RELATIVE_ENTROPY_BINS + relative_bins,
        weights=valid_weight,
        minlength=n_sessions * RELATIVE_ENTROPY_BINS,
    ).reshape(n_sessions, RELATIVE_ENTROPY_BINS)
    raw_entropy = _entropy(histogram)
    maximum_entropy = np.log2(np.maximum(np.minimum(n_valid, RELATIVE_ENTROPY_BINS), 2.0))
    dt_log_entropy = np.where(
        n_valid >= config.min_entropy_requests, raw_entropy / maximum_entropy, np.nan
    )

    sum_dt = np.bincount(index, weights=np.where(valid_dt, dt, 0.0), minlength=n_sessions)
    sum_dt_sq = np.bincount(index, weights=np.where(valid_dt, dt * dt, 0.0), minlength=n_sessions)
    mean_dt = _safe_divide(sum_dt, n_valid)
    variance_dt = _safe_divide(sum_dt_sq, n_valid) - mean_dt**2
    dt_cv = _safe_divide(np.sqrt(np.maximum(variance_dt, 0.0)), mean_dt)

    pair_x = dt[1:]
    pair_y = dt[:-1]
    pair_valid = same_session & (pair_x > 0) & (pair_y > 0)
    pair_index = index[1:][pair_valid]
    pair_x = pair_x[pair_valid]
    pair_y = pair_y[pair_valid]
    pair_weight = np.ones(pair_index.shape[0], dtype=np.float64)
    pair_count = np.bincount(pair_index, weights=pair_weight, minlength=n_sessions)
    pair_sum_x = np.bincount(pair_index, weights=pair_x, minlength=n_sessions)
    pair_sum_y = np.bincount(pair_index, weights=pair_y, minlength=n_sessions)
    pair_sum_xy = np.bincount(pair_index, weights=pair_x * pair_y, minlength=n_sessions)
    pair_sum_xx = np.bincount(pair_index, weights=pair_x * pair_x, minlength=n_sessions)
    pair_sum_yy = np.bincount(pair_index, weights=pair_y * pair_y, minlength=n_sessions)
    safe_pairs = np.maximum(pair_count, 1.0)
    covariance = pair_sum_xy - pair_sum_x * pair_sum_y / safe_pairs
    variance_x = np.maximum(pair_sum_xx - pair_sum_x * pair_sum_x / safe_pairs, 0.0)
    variance_y = np.maximum(pair_sum_yy - pair_sum_y * pair_sum_y / safe_pairs, 0.0)
    denominator = np.sqrt(variance_x * variance_y)
    with np.errstate(divide="ignore", invalid="ignore"):
        lag1 = np.where(denominator > 1e-12, covariance / np.maximum(denominator, 1e-12), 0.0)
    lag1 = np.where(pair_count >= config.min_entropy_requests, lag1, np.nan)

    pause_ratio = _safe_divide(
        np.bincount(
            index, weights=((dt >= 5.0) & valid_dt).astype(np.float64), minlength=n_sessions
        ),
        n_valid,
    )

    coordination = _coordination_features(dataset, config)
    neighbour_index = coordination.pop("_neighbour_index")
    coordination["coord_profile_corr"] = _profile_correlation(dataset, config, neighbour_index)

    values: Dict[str, np.ndarray] = {
        "n_requests": counts.astype(np.float64),
        "n_valid_dt": n_valid,
        "duration_s": duration,
        "requests_per_second": requests_per_second,
        "asset_ratio": asset_ratio,
        "error_rate": error_rate,
        "unique_pages": unique_pages,
        "requests_per_page": requests_per_page,
        "page_fanout": page_fanout,
        "back_nav_rate": back_nav_rate,
        "dt_log_entropy": dt_log_entropy,
        "dt_cv": dt_cv,
        "dt_lag1_autocorr": lag1,
        "pause_ratio": pause_ratio,
        "total_bytes": total_bytes,
        "max_response_bytes": max_bytes,
        "no_accept_language_rate": no_accept_language_rate,
        "no_accept_language_count": missing_language,
        "no_cookie_rate": no_cookie_rate,
        "no_cookie_count": missing_cookie,
        "timer_grid_share": timer_grid_share,
        "timer_grid_count": timer_grid_count,
    }
    values.update(coordination)
    return FeatureTable(values=values)
