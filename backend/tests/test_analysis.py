import pytest

from app.analysis import accuracy, predict, references
from app.models import SavedSegment, SegmentDetails


def row(segment_id, seconds=None, all_out=False, kom=None, distance=1000.0, grade=0.0, **ticks):
    saved = SavedSegment(id=segment_id, all_out=all_out, **ticks)
    seg = SegmentDetails(
        id=segment_id,
        distance=distance,
        flat_distance=distance,
        avg_grade=grade,
        pr_time=seconds,
        kom_time=kom,
    )
    return saved, seg


def test_only_all_out_segments_with_a_time_tell_my_level():
    rows = [row(1, 240, all_out=True), row(2, 400), row(3, all_out=True)]
    assert list(references(rows)) == [1]


def test_expected_time_and_chance():
    efforts = list(references([row(1, 240, all_out=True)]).values())
    result = predict(*row(2, kom=240), efforts)
    assert result.time_s == pytest.approx(240) and result.low_s < 240 < result.high_s
    assert result.chance == pytest.approx(0.5) and result.unlike == []
    assert predict(*row(3, trail=True), efforts).time_s == pytest.approx(240 * 1.08)
    assert predict(*row(2, kom=240), []) is None


def test_no_chance_when_there_is_no_kom_or_it_is_mine():
    efforts = list(references([row(1, 240, all_out=True)]).values())
    assert predict(*row(2), efforts).chance is None
    assert predict(*row(2, 200, kom=200), efforts).chance is None


def test_unlike_my_references():
    efforts = list(references([row(1, 240, all_out=True)]).values())
    assert predict(*row(2, distance=2500.0, grade=8), efforts).unlike == ["length", "steepness"]


def test_accuracy_flags_the_misfit():
    times = [240, 242, 238, 241, 480]
    result = accuracy(references([row(i, t, all_out=True) for i, t in enumerate(times)]))
    assert result.references == 5 and result.average_error > 0
    assert [c.id for c in result.checks if not c.fits] == [4]


def test_accuracy_needs_enough_references():
    result = accuracy(references([row(1, 240, all_out=True)]))
    assert (result.references, result.average_error, result.checks) == (1, None, [])
