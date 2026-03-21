"""Unit tests for :mod:`navit_osd_editor.core.coordinates`."""

from __future__ import annotations

import pytest

from navit_osd_editor.core.coordinates import (
    Coordinate,
    format_coordinate,
    parse_coordinate,
    resolve_to_pixels,
)


def test_parse_positive_pixel() -> None:
    c = parse_coordinate("10", axis="x")
    assert c == Coordinate(kind="px", value=10.0, negative_anchor=False)


def test_parse_negative_pixel_anchor() -> None:
    c = parse_coordinate("-10", axis="x")
    assert c.kind == "px"
    assert c.value == 10.0
    assert c.negative_anchor is True


def test_parse_percent() -> None:
    c = parse_coordinate("5%", axis="x")
    assert c == Coordinate(kind="pct", value=5.0, negative_anchor=False)


def test_parse_percent_float() -> None:
    c = parse_coordinate("12.5%", axis="x")
    assert c.kind == "pct"
    assert abs(c.value - 12.5) < 1e-9


def test_negative_percent_rejected() -> None:
    with pytest.raises(ValueError):
        parse_coordinate("-5%", axis="x")


def test_negative_wh_rejected() -> None:
    with pytest.raises(ValueError):
        parse_coordinate("-1", axis="w")


def test_round_trip_px() -> None:
    s = "-20"
    assert format_coordinate(parse_coordinate(s, axis="y")) == s


def test_round_trip_pct() -> None:
    s = "10%"
    assert format_coordinate(parse_coordinate(s, axis="x")) == s


def test_round_trip_pct_float_normalized() -> None:
    c = parse_coordinate("10.0%", axis="x")
    assert format_coordinate(c) == "10%"


def test_resolve_px_positive() -> None:
    c = parse_coordinate("15", axis="x")
    assert resolve_to_pixels(c, 800) == 15


def test_resolve_px_negative_anchor() -> None:
    c = parse_coordinate("-10", axis="x")
    assert resolve_to_pixels(c, 800) == 790


def test_resolve_percent() -> None:
    c = parse_coordinate("50%", axis="w")
    assert resolve_to_pixels(c, 200) == 100
