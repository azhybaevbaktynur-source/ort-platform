"""The forecast band (docs/phases/EXAM_SPACE_DESIGN.md B.4; owner answer Q4 of 2026-12-07): a pure function."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.lms.exam_prep.forecast import forecast, stale

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
ORT_SCALE = (60, 245)  # G1: the scale comes from the profile's scale preset scheme (ORT `ort_main`)


def m(score, days_ago=1):
    return (Decimal(str(score)), NOW - timedelta(days=days_ago))


def band(*mocks):
    f = forecast(list(mocks), NOW, scale=ORT_SCALE)
    return (f.low, f.high, f.based_on) if f else None


def test_no_mock_no_forecast():
    assert forecast([], NOW, scale=ORT_SCALE) is None and not stale([], NOW)


def test_one_mock_is_plus_minus_15():
    assert band(m(150)) == (135, 165, 1)
    assert band(m(152)) == (135, 165, 1)  # 137 -> 135, 167 -> 165


def test_two_mocks_weighted_with_floor_10():
    # centre (3·160 + 2·150) / 5 = 156; half-width max(10, 5) = 10 -> 146, 166 -> 145, 165
    assert band(m(160, 1), m(150, 5)) == (145, 165, 2)


def test_three_mocks_weights_3_2_1_and_cap_25():
    # centre (3·200 + 2·150 + 100) / 6 = 166.67; half-width min(25, 50) = 25 -> 141.67, 191.67 -> 140, 190
    assert band(m(200, 1), m(150, 2), m(100, 3)) == (140, 190, 3)
    # spread 20: (max − min) / 2 = 10, the floor
    assert band(m(150, 1), m(160, 2), m(140, 3)) == (140, 160, 3)


def test_spread_between_floor_and_cap():
    # (3·170 + 2·140) / 5 = 158; half-width 15 -> 143, 173 -> 145, 175
    assert band(m(170, 1), m(140, 2)) == (145, 175, 2)


def test_only_the_newest_three_count_in_any_order():
    assert band(m(100, 10), m(150, 1), m(150, 2), m(150, 3)) == (140, 160, 3)


def test_stale_after_60_days():
    old = [m(150, 61)]
    assert forecast(old, NOW, scale=ORT_SCALE) is None and stale(old, NOW)
    assert band(m(150, 59), m(240, 70)) == (135, 165, 1)  # the old one never counts


def test_rounding_half_up_to_5():
    # centre 152.5, half-width 10 -> 142.5, 162.5 -> 145, 165
    assert band(m("152.5", 1), m("152.5", 2)) == (145, 165, 2)


def test_clipping_to_the_scale():
    assert band(m(60)) == (60, 75, 1)
    assert band(m(245)) == (230, 245, 1)


def test_equal_ends_are_moved_apart():
    assert band(m(300)) == (240, 245, 1)  # both ends clip to 245
    assert band(m(0)) == (60, 65, 1)


def test_newest_at_is_the_newest_mock():
    f = forecast([m(150, 9), m(160, 2)], NOW, scale=ORT_SCALE)
    assert f.newest_at == NOW - timedelta(days=2)


def test_naive_datetimes_are_utc():
    f = forecast([(Decimal(150), (NOW - timedelta(days=1)).replace(tzinfo=None))], NOW, scale=ORT_SCALE)
    assert f is not None and f.based_on == 1


def test_another_scale_clips_to_it():
    """G1: the scale is a parameter (another exam's scheme), never the ORT literals."""
    f = forecast([m(95, 1)], NOW, scale=(0, 100))
    assert (f.low, f.high) == (80, 100)
    f = forecast([m(100, 1)], NOW, scale=(0, 100))
    assert (f.low, f.high) == (85, 100)
