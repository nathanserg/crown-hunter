import pytest

from app import predictor as p


def test_flat_is_neutral():
    assert p.grade_factor(0) == 1
    assert p.flat_distance(1000) == 1000


def test_uphill_costs_more_and_downhill_saves_less_than_theory():
    assert p.grade_factor(0.10) == pytest.approx(1.66, abs=0.02)
    assert 0.75 < p.grade_factor(-0.10) < 1


def test_profile_matches_totals_on_constant_climb():
    profile = p.flat_distance_from_profile([0, 500, 1000], [0, 50, 100])
    assert profile == pytest.approx(p.flat_distance(1000, gain=100))


def test_profile_is_scaled_to_official_distance():
    assert p.flat_distance_from_profile([0, 990], [5, 5], 1000) == pytest.approx(1000)


def test_bad_profile_is_rejected():
    with pytest.raises(ValueError):
        p.flat_distance_from_profile([0], [1])


def test_same_segment_returns_reference_time():
    assert p.predict([p.Effort(1000, 240)], 1000).seconds == pytest.approx(240)


def test_single_reference_uses_standard_exponent():
    result = p.predict([p.Effort(2000, 500)], 4000)
    assert result.seconds == pytest.approx(500 * 2**p.FATIGUE_EXPONENT)


def test_short_distances_use_a_steeper_exponent():
    result = p.predict([p.Effort(400, 80)], 800)
    assert result.seconds == pytest.approx(80 * 2**p.SHORT_EXPONENT)
    just_below, above = p.fatigue_distance(p.SHORT_BELOW_M - 1), p.fatigue_distance(3000)
    assert just_below == pytest.approx(p.SHORT_BELOW_M, abs=2) and above == 3000  # no jump


def test_many_references_move_the_exponent():
    refs = [p.Effort(d, 0.12 * d**1.12) for d in (1500, 2500, 4000, 7000, 12000, 20000)]
    assert 1.09 < p.predict(refs, 5000).exponent < 1.12


def test_ground_cancels_when_identical():
    s = p.slowdown(True, True)
    assert p.predict([p.Effort(1000, 240, s)], 1000, s).seconds == pytest.approx(240)


def test_road_reference_is_slower_on_technical_trail():
    s = p.slowdown(True, True)
    assert s == pytest.approx(1.08 * 1.12)
    assert p.predict([p.Effort(1000, 240)], 1000, s).seconds == pytest.approx(240 * s)


def test_range_widens_away_from_references():
    refs = [p.Effort(1000, 240), p.Effort(1200, 295)]
    assert p.predict(refs, 10000).log_sd > p.predict(refs, 1100).log_sd


def test_more_consistent_references_narrow_the_range():
    one = p.predict([p.Effort(1000, 240)], 1000)
    five = p.predict([p.Effort(1000, 240)] * 5, 1000)
    assert five.log_sd < one.log_sd


def test_chance_is_half_at_predicted_time():
    result = p.predict([p.Effort(1000, 240)], 1000)
    assert result.chance_of_beating(240) == pytest.approx(0.5)
    assert result.chance_of_beating(200) < 0.05
    assert result.chance_of_beating(result.high) == pytest.approx(0.9, abs=0.001)


def test_no_references():
    with pytest.raises(ValueError):
        p.predict([], 1000)


def test_similarity():
    assert p.similarity(0.10, 0.25) == 1
    assert p.similarity(0.10, -0.10) == pytest.approx(p.OPPOSITE_WEIGHT)
    assert p.OPPOSITE_WEIGHT < p.similarity(0.10, 0) < 1


def climbs_and_descents():
    """Someone with normal fatigue who takes 144 s to climb 600 m, 180 s to descend it."""
    curve = [(d, (d / 600) ** p.SHORT_EXPONENT) for d in (400, 600, 900)]
    return [p.Effort(d, 144 * c, grade=0.1) for d, c in curve] + [
        p.Effort(d, 180 * c, grade=-0.1) for d, c in curve
    ]


def test_climbs_are_predicted_from_climbs():
    refs = climbs_and_descents()
    assert p.predict(refs, 600, target_grade=0.1).seconds == pytest.approx(144, rel=0.03)
    assert p.predict(refs, 600, target_grade=-0.1).seconds == pytest.approx(180, rel=0.03)


def test_only_descents_give_a_wide_range_for_a_climb():
    refs = [e for e in climbs_and_descents() if e.grade < 0]
    climb = p.predict(refs, 600, target_grade=0.1)
    assert climb.log_sd > 1.5 * p.predict(refs, 600, target_grade=-0.1).log_sd


def test_consistent_references_all_fit():
    checks = p.check_references(climbs_and_descents())
    assert all(c.fits for c in checks)
    assert all(abs(c.error) < 0.06 for c in checks)


def test_only_the_misfit_is_flagged():
    refs = climbs_and_descents() + [p.Effort(500, 270, grade=-0.1)]
    assert [c.fits for c in p.check_references(refs)] == [True] * 6 + [False]


def test_check_needs_enough_references():
    assert p.check_references(climbs_and_descents()[:2]) == []
