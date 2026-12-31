"""My chances on each segment, worked out from the ones I ticked All-out. Nothing here is
saved: it is calculated each time from the current Strava data."""

from app import predictor
from app.models import SavedSegment, SegmentDetails
from app.predictor import Effort
from app.schemas import AccuracyOut, CheckOut, PredictionOut

UNLIKE_LENGTH = 2  # times shorter or longer than all my references
UNLIKE_GRADE = 0.05  # away from the grade of every reference

Row = tuple[SavedSegment, SegmentDetails]


def references(rows: list[Row]) -> dict[int, Effort]:
    """The efforts that tell my level, by segment id."""
    return {
        saved.id: Effort(seg.flat_distance, seg.pr_time, _slowdown(saved), _grade(seg))
        for saved, seg in rows
        if saved.all_out and seg.pr_time and seg.flat_distance > 0
    }


def predict(
    saved: SavedSegment, seg: SegmentDetails, efforts: list[Effort]
) -> PredictionOut | None:
    """The time I can expect if I go all-out."""
    if not efforts or seg.flat_distance <= 0:
        return None
    grade = _grade(seg)
    result = predictor.predict(efforts, seg.flat_distance, _slowdown(saved), grade)
    mine = seg.pr_time is not None and seg.kom_time is not None and seg.pr_time <= seg.kom_time

    unlike = []
    lengths = [e.flat_distance for e in efforts]
    if not min(lengths) / UNLIKE_LENGTH <= seg.flat_distance <= max(lengths) * UNLIKE_LENGTH:
        unlike.append("length")
    if all(abs(e.grade - grade) > UNLIKE_GRADE for e in efforts):
        unlike.append("steepness")

    return PredictionOut(
        time_s=result.seconds,
        low_s=result.low,
        high_s=result.high,
        chance=result.chance_of_beating(seg.kom_time) if seg.kom_time and not mine else None,
        unlike=unlike,
    )


def accuracy(efforts: dict[int, Effort]) -> AccuracyOut:
    checks = predictor.check_references(list(efforts.values()))
    return AccuracyOut(
        references=len(efforts),
        needed=predictor.MIN_TO_CHECK,
        average_error=sum(abs(c.error) for c in checks) / len(checks) if checks else None,
        checks=[
            CheckOut(id=segment_id, predicted_s=c.predicted, error=c.error, fits=c.fits)
            for segment_id, c in zip(efforts, checks, strict=False)  # no checks if too few
        ],
    )


def _slowdown(saved: SavedSegment) -> float:
    return predictor.slowdown(saved.trail, saved.technical)


def _grade(seg: SegmentDetails) -> float:
    return seg.avg_grade / 100
