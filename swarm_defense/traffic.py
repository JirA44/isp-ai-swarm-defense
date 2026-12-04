"""Synthetic traffic generation for human sessions and AI swarms.

The generator emits request level telemetry, not pre-aggregated sessions, so the
feature extractor can be exercised exactly like a production edge pipeline.
Every profile below is documented: the inter-arrival process is log-normal with
an explicit pause component, assets are loaded in bursts that follow page views,
HTTP error mixes differ between browsers and scrapers, and the arrival process
differs between scattered humans, congested NAT populations and synchronised
swarms.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from enum import IntEnum
from typing import Dict, List, Sequence, Tuple

import numpy as np

from .config import TrafficConfig


class Label(IntEnum):
    """Ground truth labels used by the evaluation harness."""

    HUMAN = 0
    AI_DISGUISED = 1
    AI_HARDENED = 2


class Subtype(IntEnum):
    """Fine grained traffic subtypes used for reporting and edge case coverage."""

    HUMAN_NORMAL = 0
    HUMAN_FAST = 1
    HUMAN_SLOW = 2
    HUMAN_SHORT = 3
    HUMAN_LONG = 4
    HUMAN_BULK = 5
    HUMAN_NAT = 6
    AI_DISGUISED = 7
    AI_HARDENED_SWARM = 8
    AI_HARDENED_SCATTER = 9


@dataclass(frozen=True)
class TrafficProfile:
    """Behavioural profile of one traffic subtype.

    Inter-arrival times follow a log-normal law whose parameters are expressed in
    log space.  ``pause_prob`` injects human reading breaks.  ``p_asset`` and
    ``p_asset_burst`` control the share of CSS, image and script requests, with a
    higher probability right after a page view to mimic parallel asset loading.
    ``timer_grid`` quantises inter-arrivals, a strong tell for scripted clients.
    """

    requests_median: float
    requests_sigma: float
    requests_min: int
    requests_max: int
    uniform_requests: bool = False
    dt_mu: float = 0.588
    dt_sigma: float = 1.05
    pause_prob: float = 0.05
    pause_min: float = 6.0
    pause_max: float = 45.0
    p_asset: float = 0.35
    p_asset_burst: float = 0.85
    burst_window: float = 0.25
    error_404: float = 0.015
    error_403: float = 0.004
    error_500: float = 0.003
    p_accept_language: float = 0.985
    p_cookie: float = 0.990
    timer_grid: float = 0.0
    page_forward: float = 0.20
    page_back: float = 0.045
    template: bool = False
    bulk_bytes: bool = False


PROFILES: Dict[int, TrafficProfile] = {
    Subtype.HUMAN_NORMAL: TrafficProfile(
        requests_median=22.0,
        requests_sigma=0.85,
        requests_min=4,
        requests_max=400,
        dt_mu=math.log(1.8),
        dt_sigma=1.05,
        pause_prob=0.05,
        p_asset=0.35,
        p_asset_burst=0.85,
        error_404=0.015,
        error_403=0.004,
        error_500=0.003,
    ),
    Subtype.HUMAN_FAST: TrafficProfile(
        requests_median=30.0,
        requests_sigma=0.70,
        requests_min=6,
        requests_max=500,
        dt_mu=math.log(0.25),
        dt_sigma=0.90,
        pause_prob=0.01,
        pause_min=4.0,
        pause_max=20.0,
        p_asset=0.30,
        p_asset_burst=0.92,
        error_404=0.020,
        error_403=0.005,
        error_500=0.003,
        p_accept_language=0.980,
        p_cookie=0.995,
        page_forward=0.22,
        page_back=0.050,
    ),
    Subtype.HUMAN_SLOW: TrafficProfile(
        requests_median=12.0,
        requests_sigma=0.80,
        requests_min=3,
        requests_max=200,
        dt_mu=math.log(6.0),
        dt_sigma=1.10,
        pause_prob=0.06,
        pause_min=15.0,
        pause_max=90.0,
        p_asset=0.35,
        p_asset_burst=0.85,
        error_404=0.015,
        error_403=0.004,
        error_500=0.003,
    ),
    Subtype.HUMAN_SHORT: TrafficProfile(
        requests_median=2.0,
        requests_sigma=1.0,
        requests_min=1,
        requests_max=4,
        uniform_requests=True,
        dt_mu=math.log(1.2),
        dt_sigma=1.00,
        pause_prob=0.0,
        p_asset=0.30,
        p_asset_burst=0.70,
        error_404=0.020,
        error_403=0.005,
        error_500=0.003,
        p_accept_language=0.980,
        page_forward=0.25,
        page_back=0.050,
    ),
    Subtype.HUMAN_LONG: TrafficProfile(
        requests_median=900.0,
        requests_sigma=0.50,
        requests_min=500,
        requests_max=1600,
        dt_mu=math.log(1.2),
        dt_sigma=1.20,
        pause_prob=0.08,
        pause_min=20.0,
        pause_max=120.0,
        p_asset=0.35,
        p_asset_burst=0.85,
        error_404=0.015,
        error_403=0.004,
        error_500=0.003,
        page_forward=0.20,
        page_back=0.050,
    ),
    Subtype.HUMAN_BULK: TrafficProfile(
        requests_median=10.0,
        requests_sigma=0.90,
        requests_min=3,
        requests_max=20,
        uniform_requests=True,
        dt_mu=math.log(3.0),
        dt_sigma=1.00,
        pause_prob=0.02,
        p_asset=0.28,
        p_asset_burst=0.60,
        error_404=0.010,
        error_403=0.003,
        error_500=0.002,
        page_forward=0.20,
        page_back=0.020,
        bulk_bytes=True,
    ),
    Subtype.HUMAN_NAT: TrafficProfile(
        requests_median=60.0,
        requests_sigma=0.80,
        requests_min=8,
        requests_max=300,
        dt_mu=math.log(1.8),
        dt_sigma=1.05,
        pause_prob=0.05,
        p_asset=0.35,
        p_asset_burst=0.85,
        error_404=0.015,
        error_403=0.004,
        error_500=0.003,
        page_forward=0.20,
        page_back=0.045,
    ),
    Subtype.AI_DISGUISED: TrafficProfile(
        requests_median=110.0,
        requests_sigma=0.25,
        requests_min=30,
        requests_max=400,
        dt_mu=math.log(0.9),
        dt_sigma=0.95,
        pause_prob=0.005,
        pause_min=5.0,
        pause_max=30.0,
        p_asset=0.06,
        p_asset_burst=0.08,
        error_404=0.180,
        error_403=0.050,
        error_500=0.070,
        p_accept_language=0.250,
        p_cookie=0.150,
        timer_grid=0.010,
        page_forward=0.550,
        page_back=0.000,
    ),
    Subtype.AI_HARDENED_SWARM: TrafficProfile(
        requests_median=70.0,
        requests_sigma=0.12,
        requests_min=40,
        requests_max=200,
        dt_mu=math.log(1.6),
        dt_sigma=1.00,
        pause_prob=0.03,
        pause_min=8.0,
        pause_max=30.0,
        p_asset=0.36,
        p_asset_burst=0.80,
        error_404=0.020,
        error_403=0.005,
        error_500=0.003,
        p_accept_language=0.980,
        p_cookie=0.985,
        page_forward=0.210,
        page_back=0.050,
        template=True,
    ),
    Subtype.AI_HARDENED_SCATTER: TrafficProfile(
        requests_median=70.0,
        requests_sigma=0.18,
        requests_min=40,
        requests_max=200,
        dt_mu=math.log(1.6),
        dt_sigma=1.00,
        pause_prob=0.03,
        pause_min=8.0,
        pause_max=30.0,
        p_asset=0.36,
        p_asset_burst=0.80,
        error_404=0.020,
        error_403=0.005,
        error_500=0.003,
        p_accept_language=0.980,
        p_cookie=0.985,
        page_forward=0.210,
        page_back=0.050,
        template=True,
    ),
}

HUMAN_SUBTYPES = tuple(s for s in Subtype if s.value <= Subtype.HUMAN_NAT.value)
AI_SUBTYPES = (
    Subtype.AI_DISGUISED,
    Subtype.AI_HARDENED_SWARM,
    Subtype.AI_HARDENED_SCATTER,
)


@dataclass
class TrafficDataset:
    """Container of the generated telemetry.

    Request level arrays are aligned on a flat index space; ``request_offsets``
    gives the boundaries of each session inside that space.
    """

    session_start: np.ndarray
    session_label: np.ndarray
    session_subtype: np.ndarray
    session_cohort: np.ndarray
    session_requests: np.ndarray
    request_offsets: np.ndarray
    request_session: np.ndarray
    request_time: np.ndarray
    request_dt: np.ndarray
    request_asset: np.ndarray
    request_status: np.ndarray
    request_bytes: np.ndarray
    request_accept_language: np.ndarray
    request_cookie: np.ndarray
    request_page: np.ndarray

    @property
    def n_sessions(self) -> int:
        """Number of sessions in the dataset."""
        return int(self.session_start.shape[0])

    @property
    def n_requests(self) -> int:
        """Number of requests in the dataset."""
        return int(self.request_offsets[-1])

    def counts_by_subtype(self) -> Dict[int, int]:
        """Number of sessions per traffic subtype."""
        values, counts = np.unique(self.session_subtype, return_counts=True)
        return {int(v): int(c) for v, c in zip(values, counts)}


def _rank_within_group(group_key: np.ndarray, random_key: np.ndarray) -> np.ndarray:
    """Return the rank of each element inside its group, randomised inside groups."""
    order = np.lexsort((random_key, group_key))
    ordered_groups = group_key[order]
    new_group = np.empty(ordered_groups.shape[0], dtype=bool)
    new_group[0] = True
    new_group[1:] = ordered_groups[1:] != ordered_groups[:-1]
    group_starts = np.flatnonzero(new_group)
    group_counts = np.diff(np.append(group_starts, ordered_groups.shape[0]))
    rank_sorted = np.arange(ordered_groups.shape[0]) - np.repeat(group_starts, group_counts)
    rank = np.empty(ordered_groups.shape[0], dtype=np.int64)
    rank[order] = rank_sorted
    return rank


def _arrival_times(
    config: TrafficConfig,
    subtype: np.ndarray,
    cohort: np.ndarray,
    rng_time: np.random.Generator,
) -> np.ndarray:
    """Draw the absolute start time of every session.

    The arrival process depends on the attribution cohort, so the cohort
    assignment is computed first and reused here: a swarm is only synchronised
    inside its own cohort.
    """
    n_sessions = subtype.shape[0]
    day = config.day_seconds
    start = np.empty(n_sessions, dtype=np.float64)

    nat_mask = subtype == Subtype.HUMAN_NAT
    nat_count = int(nat_mask.sum())
    if nat_count:
        rush = rng_time.integers(0, config.nat_rush_count, size=nat_count)
        anchors = (rush.astype(np.float64) + 0.5) * (day / config.nat_rush_count)
        start[nat_mask] = anchors + rng_time.uniform(0.0, config.nat_rush_span_seconds, nat_count)

    human_mask = subtype < Subtype.HUMAN_NAT
    human_count = int(human_mask.sum())
    if human_count:
        if config.uniform_human_arrival:
            start[human_mask] = rng_time.uniform(0.0, day, human_count)
        else:
            draw = rng_time.random(human_count)
            day_part = rng_time.uniform(0.0, 8.0 * 3600.0, human_count)
            evening_part = rng_time.uniform(8.0 * 3600.0, 23.0 * 3600.0, human_count)
            start[human_mask] = np.where(draw < config.human_rush_share, evening_part, day_part)

    swarm_mask = (subtype == Subtype.AI_DISGUISED) | (subtype == Subtype.AI_HARDENED_SWARM)
    swarm_count = int(swarm_mask.sum())
    if swarm_count:
        swarm_cohort = cohort[swarm_mask]
        anchor_index = rng_time.integers(0, config.swarm_anchors, size=swarm_count)
        group_key = swarm_cohort * config.swarm_anchors + anchor_index
        unique_groups, inverse = np.unique(group_key, return_inverse=True)
        offset_scale = min(200.0, day / (4.0 * max(config.swarm_anchors, 1)))
        group_offset = rng_time.uniform(-offset_scale, offset_scale, unique_groups.shape[0])
        anchor_time = (anchor_index.astype(np.float64) + 0.5) * (day / config.swarm_anchors)
        anchor_time = anchor_time + group_offset[inverse]
        rank = _rank_within_group(group_key, rng_time.random(swarm_count))
        jitter = rng_time.normal(0.0, config.swarm_jitter_seconds, swarm_count)
        start[swarm_mask] = anchor_time + rank * config.swarm_spacing_seconds + jitter

    scatter_mask = subtype == Subtype.AI_HARDENED_SCATTER
    scatter_count = int(scatter_mask.sum())
    if scatter_count:
        start[scatter_mask] = rng_time.uniform(0.0, day, scatter_count)

    return np.clip(start, 0.0, day)


def _cohorts(
    config: TrafficConfig,
    subtype: np.ndarray,
    rng_time: np.random.Generator,
) -> np.ndarray:
    """Assign an attribution cohort (subnet cell) to every session."""
    n_sessions = subtype.shape[0]
    cohort = np.zeros(n_sessions, dtype=np.int64)
    human_mask = subtype <= Subtype.HUMAN_NAT
    human_count = int(human_mask.sum())
    if human_count:
        draw = rng_time.random(human_count)
        heavy = np.floor(config.human_cohorts * np.power(draw, 4.0)).astype(np.int64)
        cohort[human_mask] = np.minimum(heavy, config.human_cohorts - 1)
    nat_mask = subtype == Subtype.HUMAN_NAT
    nat_count = int(nat_mask.sum())
    if nat_count:
        cohort[nat_mask] = config.human_cohorts + rng_time.integers(0, config.nat_cohorts, nat_count)
    swarm_mask = (subtype == Subtype.AI_DISGUISED) | (subtype == Subtype.AI_HARDENED_SWARM)
    swarm_count = int(swarm_mask.sum())
    if swarm_count:
        cohort[swarm_mask] = 100000 + rng_time.integers(0, config.attack_cohorts, swarm_count)
    scatter_mask = subtype == Subtype.AI_HARDENED_SCATTER
    scatter_count = int(scatter_mask.sum())
    if scatter_count:
        cohort[scatter_mask] = 200000 + rng_time.integers(0, max(1, config.attack_cohorts // 2), scatter_count)
    return cohort


def fit_dataset_window(dataset: TrafficDataset, window_seconds: float) -> TrafficDataset:
    """Map the start times of a dataset inside a window of the given length.

    The traffic generator clips the start times of a swarm on the bounds of
    its own day, so a population generated for a short window can end up
    slightly outside of it.  The mapping is linear and keeps every relative
    distance, therefore the arrival structure of the population is preserved
    while no session can spill into the next window.
    """
    if dataset.n_sessions == 0:
        return dataset
    limit = max(float(window_seconds) - 1.0, 1e-6)
    highest = float(dataset.session_start.max())
    if highest <= 0.0:
        return dataset
    scale = limit / highest
    new_start = dataset.session_start * scale
    shift = new_start - dataset.session_start
    request_shift = shift[dataset.request_session.astype(np.int64)]
    return replace(
        dataset,
        session_start=new_start,
        request_time=dataset.request_time + request_shift,
    )


def merge_datasets(parts: Sequence[Tuple[TrafficDataset, float]]) -> TrafficDataset:
    """Merge datasets generated for disjoint time windows into one timeline.

    Every part carries its own offset in seconds, so the merged dataset holds
    a single continuous stream of timestamps.  The attribution cohorts of each
    part are renumbered on disjoint ranges, therefore the coordination graph of
    the merged dataset never mixes two populations that were generated apart.
    The request level arrays are re-indexed so that the flat request space
    stays aligned with the session offsets.
    """
    if not parts:
        raise ValueError("at least one dataset is required to merge")

    session_start: List[np.ndarray] = []
    session_label: List[np.ndarray] = []
    session_subtype: List[np.ndarray] = []
    session_cohort: List[np.ndarray] = []
    session_requests: List[np.ndarray] = []
    request_session: List[np.ndarray] = []
    request_time: List[np.ndarray] = []
    request_dt: List[np.ndarray] = []
    request_asset: List[np.ndarray] = []
    request_status: List[np.ndarray] = []
    request_bytes: List[np.ndarray] = []
    request_accept_language: List[np.ndarray] = []
    request_cookie: List[np.ndarray] = []
    request_page: List[np.ndarray] = []

    session_base = 0
    cohort_base = 0
    for dataset, offset in parts:
        unique = np.unique(dataset.session_cohort)
        remap = np.searchsorted(unique, dataset.session_cohort) + cohort_base
        cohort_base += int(unique.shape[0])
        session_start.append(dataset.session_start + float(offset))
        session_label.append(dataset.session_label)
        session_subtype.append(dataset.session_subtype)
        session_cohort.append(remap.astype(np.int64))
        session_requests.append(dataset.session_requests)
        request_session.append(dataset.request_session.astype(np.int64) + session_base)
        request_time.append(dataset.request_time + float(offset))
        request_dt.append(dataset.request_dt)
        request_asset.append(dataset.request_asset)
        request_status.append(dataset.request_status)
        request_bytes.append(dataset.request_bytes)
        request_accept_language.append(dataset.request_accept_language)
        request_cookie.append(dataset.request_cookie)
        request_page.append(dataset.request_page)
        session_base += dataset.n_sessions

    merged_counts = np.concatenate(session_requests).astype(np.int64)
    offsets = np.zeros(merged_counts.shape[0] + 1, dtype=np.int64)
    np.cumsum(merged_counts, out=offsets[1:])

    return TrafficDataset(
        session_start=np.concatenate(session_start).astype(np.float64),
        session_label=np.concatenate(session_label).astype(np.int8),
        session_subtype=np.concatenate(session_subtype).astype(np.int8),
        session_cohort=np.concatenate(session_cohort),
        session_requests=merged_counts,
        request_offsets=offsets,
        request_session=np.concatenate(request_session).astype(np.int32),
        request_time=np.concatenate(request_time).astype(np.float64),
        request_dt=np.concatenate(request_dt).astype(np.float64),
        request_asset=np.concatenate(request_asset),
        request_status=np.concatenate(request_status).astype(np.int16),
        request_bytes=np.concatenate(request_bytes).astype(np.int64),
        request_accept_language=np.concatenate(request_accept_language),
        request_cookie=np.concatenate(request_cookie),
        request_page=np.concatenate(request_page).astype(np.int64),
    )


def generate_traffic(config: TrafficConfig, n_sessions: int, seed: int) -> TrafficDataset:
    """Generate a fully deterministic traffic dataset.

    The population is split into human subtypes and AI subtypes.  Humans arrive
    according to a diurnal mixture, NAT populations arrive in rushes, swarms
    arrive in synchronised bursts with a short spacing, and scattered hardened
    bots arrive uniformly over the day.  Two hardened subtypes replay a shared
    timing template, which is the artefact the graph layer is designed to catch.
    """
    seeds = np.random.SeedSequence(seed).spawn(6)
    rng_mix = np.random.default_rng(seeds[0])
    rng_shape = np.random.default_rng(seeds[1])
    rng_time = np.random.default_rng(seeds[2])
    rng_header = np.random.default_rng(seeds[3])
    rng_payload = np.random.default_rng(seeds[4])
    rng_template = np.random.default_rng(seeds[5])

    order = [
        Subtype.HUMAN_NORMAL,
        Subtype.HUMAN_FAST,
        Subtype.HUMAN_SLOW,
        Subtype.HUMAN_SHORT,
        Subtype.HUMAN_LONG,
        Subtype.HUMAN_BULK,
        Subtype.HUMAN_NAT,
        Subtype.AI_DISGUISED,
        Subtype.AI_HARDENED_SWARM,
        Subtype.AI_HARDENED_SCATTER,
    ]
    ratios = np.array(
        [
            config.human_normal_ratio,
            config.human_fast_ratio,
            config.human_slow_ratio,
            config.human_short_ratio,
            config.human_long_ratio,
            config.human_bulk_ratio,
            config.human_nat_ratio,
            config.ai_disguised_ratio,
            config.ai_hardened_swarm_ratio,
            config.ai_hardened_scatter_ratio,
        ],
        dtype=np.float64,
    )
    ratios = ratios / ratios.sum()
    cumulative = np.cumsum(ratios)
    subtype = np.searchsorted(cumulative, rng_mix.random(n_sessions), side="right").astype(np.int8)

    counts = np.zeros(n_sessions, dtype=np.int64)
    for st in order:
        mask = subtype == st
        count = int(mask.sum())
        if count == 0:
            continue
        profile = PROFILES[st]
        if profile.uniform_requests:
            values = rng_shape.integers(profile.requests_min, profile.requests_max + 1, size=count)
        else:
            raw = rng_shape.normal(
                math.log(profile.requests_median), profile.requests_sigma, size=count
            )
            values = np.clip(np.exp(raw), profile.requests_min, profile.requests_max)
            values = np.round(values).astype(np.int64)
        counts[mask] = values

    offsets = np.zeros(n_sessions + 1, dtype=np.int64)
    np.cumsum(counts, out=offsets[1:])
    n_requests = int(offsets[-1])
    request_session = np.repeat(np.arange(n_sessions, dtype=np.int32), counts)
    flat_subtype = subtype[request_session]
    local_position = np.arange(n_requests, dtype=np.int64) - offsets[:-1][request_session]

    base = rng_template.standard_normal(config.template_length)
    kernel = np.ones(5, dtype=np.float64) / 5.0
    smoothed = np.convolve(base, kernel, mode="same")
    template = 0.55 * base + 0.45 * smoothed
    template = (template - template.mean()) / (template.std() + 1e-9)

    dt = np.zeros(n_requests, dtype=np.float64)
    amplitude = 1.0 + 0.08 * rng_shape.standard_normal(n_sessions)
    for st in order:
        mask = flat_subtype == st
        count = int(mask.sum())
        if count == 0:
            continue
        profile = PROFILES[st]
        ridx = np.flatnonzero(mask)
        if profile.template:
            sessions = request_session[ridx]
            local = local_position[ridx] % config.template_length
            shape = template[local]
            amp = amplitude[sessions]
            values = np.exp(profile.dt_mu + profile.dt_sigma * amp * shape)
        else:
            values = np.exp(profile.dt_mu + profile.dt_sigma * rng_shape.standard_normal(count))
        if profile.pause_prob > 0.0:
            paused = rng_shape.random(count) < profile.pause_prob
            n_paused = int(paused.sum())
            if n_paused:
                values[paused] = rng_shape.uniform(profile.pause_min, profile.pause_max, n_paused)
        if profile.timer_grid > 0.0:
            values = np.round(values / profile.timer_grid) * profile.timer_grid
        else:
            values = np.round(values * 1000.0) / 1000.0
        dt[ridx] = values

    dt[offsets[:-1]] = 0.0

    cohort = _cohorts(config, subtype, rng_time)
    session_start = _arrival_times(config, subtype, cohort, rng_time)

    cumulative_dt = np.cumsum(dt)
    base_cumulative = cumulative_dt[offsets[:-1]]
    request_time = session_start[request_session] + (
        cumulative_dt - base_cumulative[request_session]
    )

    asset_probability = np.zeros(n_requests, dtype=np.float64)
    for st in order:
        mask = flat_subtype == st
        count = int(mask.sum())
        if count == 0:
            continue
        profile = PROFILES[st]
        ridx = np.flatnonzero(mask)
        burst = dt[ridx] < profile.burst_window
        probability = np.where(burst, profile.p_asset_burst, profile.p_asset)
        asset_probability[ridx] = probability
    request_asset = rng_header.random(n_requests) < asset_probability
    request_asset[offsets[:-1]] = False

    status = np.full(n_requests, 200, dtype=np.int16)
    for st in order:
        mask = flat_subtype == st
        count = int(mask.sum())
        if count == 0:
            continue
        profile = PROFILES[st]
        ridx = np.flatnonzero(mask)
        draw = rng_header.random(count)
        local_status = np.full(count, 200, dtype=np.int16)
        local_status[draw < profile.error_404] = 404
        local_status[(draw >= profile.error_404) & (draw < profile.error_404 + profile.error_403)] = 403
        local_status[
            (draw >= profile.error_404 + profile.error_403)
            & (draw < profile.error_404 + profile.error_403 + profile.error_500)
        ] = 500
        status[ridx] = local_status

    payload = np.exp(rng_payload.normal(8.2, 1.1, size=n_requests))
    payload = payload * np.where(request_asset, 6.0, 1.0)
    request_bytes = np.clip(payload, 120, 2_000_000).astype(np.int64)
    bulk_mask = subtype == Subtype.HUMAN_BULK
    bulk_sessions = np.flatnonzero(bulk_mask)
    if bulk_sessions.size:
        pick = offsets[bulk_sessions] + rng_payload.integers(
            0, counts[bulk_sessions], size=bulk_sessions.size
        )
        magnitude = rng_payload.uniform(20e6, 200e6, size=bulk_sessions.size)
        request_bytes[pick] = magnitude.astype(np.int64)

    accept_language_probability = np.ones(n_requests, dtype=np.float64)
    cookie_probability = np.ones(n_requests, dtype=np.float64)
    for st in order:
        mask = flat_subtype == st
        count = int(mask.sum())
        if count == 0:
            continue
        profile = PROFILES[st]
        ridx = np.flatnonzero(mask)
        accept_language_probability[ridx] = profile.p_accept_language
        cookie_probability[ridx] = profile.p_cookie
    request_accept_language = rng_header.random(n_requests) < accept_language_probability
    request_cookie = rng_header.random(n_requests) < cookie_probability

    increments = np.zeros(n_requests, dtype=np.int64)
    for st in order:
        mask = flat_subtype == st
        count = int(mask.sum())
        if count == 0:
            continue
        profile = PROFILES[st]
        ridx = np.flatnonzero(mask)
        draw = rng_header.random(count)
        local_inc = np.zeros(count, dtype=np.int64)
        local_inc[draw < profile.page_forward] = 1
        local_inc[
            (draw >= profile.page_forward) & (draw < profile.page_forward + profile.page_back)
        ] = -1
        increments[ridx] = local_inc
    increments[offsets[:-1]] = 0
    cumulative_pages = np.cumsum(increments)
    page_base = cumulative_pages[offsets[:-1]]
    request_page = np.maximum(cumulative_pages - page_base[request_session], 0).astype(np.int64)

    label = np.where(
        subtype == Subtype.AI_DISGUISED,
        Label.AI_DISGUISED,
        np.where(subtype <= Subtype.HUMAN_NAT, Label.HUMAN, Label.AI_HARDENED),
    ).astype(np.int8)

    return TrafficDataset(
        session_start=session_start,
        session_label=label,
        session_subtype=subtype,
        session_cohort=cohort,
        session_requests=counts,
        request_offsets=offsets,
        request_session=request_session,
        request_time=request_time,
        request_dt=dt,
        request_asset=request_asset,
        request_status=status,
        request_bytes=request_bytes,
        request_accept_language=request_accept_language,
        request_cookie=request_cookie,
        request_page=request_page,
    )
