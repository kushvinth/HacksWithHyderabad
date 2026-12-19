"""Weekly roll-up (spec §7.5): 13 buckets of 7 days; the last bucket absorbs a trailing part-week only."""
from __future__ import annotations

from .money import ZERO, q2
from .types import Projection, WeekBucket


def weekly(projection: Projection, weeks: int = 13) -> tuple[WeekBucket, ...]:
    """Sum inflows/outflows per 7-day bucket; closing = closing of the bucket's last day."""
    series = projection.series
    last_day = len(series) - 1
    buckets: list[WeekBucket] = []
    for week in range(weeks):
        start = week * 7
        if start > last_day:
            break
        end = min(start + 6, last_day)
        if week == weeks - 1 and last_day - end < 7:
            end = last_day  # only a trailing part-week (e.g. day 91 of a 13-week view) is absorbed
        points = series[start : end + 1]
        buckets.append(
            WeekBucket(
                week=week + 1,
                start_day=start,
                end_day=end,
                start_date=points[0].date,
                end_date=points[-1].date,
                inflow=q2(sum((p.inflow for p in points), ZERO)),
                outflow=q2(sum((p.outflow for p in points), ZERO)),
                closing=points[-1].closing,
            )
        )
    return tuple(buckets)
