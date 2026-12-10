"""Diagnostic slice D3, pure functions (DIAGNOSTIC_ONBOARDING_DESIGN C.5; Part D row D3): the Beta bands, the source
and age weights, the module marks (owner Q4, Q5), prerequisite order, the time-budget cut and the weeks < 2 rule. No
database."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.lms.plans import build, estimate as est, ids
from app.lms.plans.build import ModuleIn, build_plan, mark_of
from app.lms.plans.estimate import Evidence

TODAY = date(2026, 12, 7)


def ev(topic, source, n, correct, *, days=0):
    return Evidence(topic_id=topic, source=source, day=TODAY - timedelta(days=days), value=float(correct), n=n)


def estimates(*rows):
    return est.aggregate(rows, TODAY)


def mod(mid, topics, *, index=None, group=(0, 0, ""), minutes=60, has_review=False, prereqs=(), override=None,
        first_items=None):
    return ModuleIn(id=mid, course_id="lc", group=group, index=index if index is not None else int(mid[1:]),
                    topics=list(topics), minutes=minutes, has_review=has_review, prereqs=set(prereqs),
                    override=override, first_items=first_items or {})


# ------------------------------------------------------------------ bands

@pytest.mark.parametrize("n,correct,band,lean", [
    (0, 0, "unknown", None),     # no evidence
    (1, 1, "unknown", None),     # n_eff 1 < 1.5
    (1, 0, "unknown", None),
    (2, 0, "weak", None),        # hi ~ 0.57 <= 0.60
    (2, 2, "mixed", "yes"),      # p = 0.7, lo ~ 0.43: «скорее знаешь», not strong
    (2, 1, "mixed", None),
    (4, 0, "weak", None),
    (4, 4, "mixed", "yes"),      # lo ~ 0.58 < 0.60: the rule's number (C.5's prose example rounds it up)
    (8, 8, "strong", None),      # lo ~ 0.72, n_eff 8
])
def test_beta_bands_at_n(n, correct, band, lean):
    e = estimates(ev("t", "diagnostic", n, correct)).get("t") if n else est.finish(est.Estimate())
    assert (e.band, e.lean) == (band, lean)


def test_two_diagnostic_answers_match_the_design_numbers():
    wrong = estimates(ev("t", "diagnostic", 2, 0))["t"]
    right = estimates(ev("t", "diagnostic", 2, 2))["t"]
    assert wrong.band == "weak" and 0.55 < wrong.hi < 0.60
    assert right.p == pytest.approx(0.7) and 0.40 < right.lo < 0.45


def test_strong_needs_n_eff_four():
    # five lesson-check answers right: n_eff 2.5 (< 4) is never strong however high p is
    e = estimates(ev("t", "lesson", 5, 5))["t"]
    assert e.w_total == pytest.approx(2.5) and e.band == "mixed"


def test_beta_quantiles_against_known_values():
    assert est.beta_cdf(0.5, 2, 2) == pytest.approx(0.5)
    assert est.beta_ppf(0.5, 3, 3) == pytest.approx(0.5, abs=1e-6)
    assert est.beta_ppf(0.9, 1, 1) == pytest.approx(0.9, abs=1e-6)  # the uniform


# ------------------------------------------------------------------ weights

def test_source_weights_live_in_one_file():
    assert ids.SOURCE_WEIGHTS == {"diagnostic": 1.0, "mock": 1.0, "test": 0.8, "practice": 0.8, "lesson": 0.5}
    assert "lesson" not in ids.EXTERNAL_SOURCES and "diagnostic" in ids.EXTERNAL_SOURCES


@pytest.mark.parametrize("source,w", [("diagnostic", 1.0), ("mock", 1.0), ("test", 0.8), ("practice", 0.8),
                                      ("lesson", 0.5)])
def test_source_weight_of_one_answer(source, w):
    e = estimates(ev("t", source, 1, 1))["t"]
    assert e.w_total == pytest.approx(w) and e.w_correct == pytest.approx(w)
    assert e.n_ext == (0 if source == "lesson" else 1) and e.n_diag == (1 if source == "diagnostic" else 0)


def test_source_of_an_assessment():
    s = est.source_of
    assert s(placement="diagnostic", preset="none", is_practice=False, mock_preset="ort_main") == "diagnostic"
    assert s(placement="lesson", preset="none", is_practice=False, mock_preset="ort_main") == "lesson"
    assert s(placement="tests", preset="none", is_practice=True, mock_preset="ort_main") == "practice"
    assert s(placement="tests", preset="ort_main", is_practice=False, mock_preset="ort_main") == "mock"
    assert s(placement="tests", preset="none", is_practice=False, mock_preset="ort_main") == "test"
    assert s(placement="tests", preset="ort_main", is_practice=False, mock_preset=None) == "test"
    # one course per exam: a module review in the lesson placement keeps the `test` source
    assert s(placement="lesson", preset="none", is_practice=False, mock_preset="ort_main", review=True) == "test"


def test_age_weight_half_life_and_cut():
    assert est.age_weight(0) == 1.0
    assert est.age_weight(90) == pytest.approx(0.5)
    assert est.age_weight(180) == pytest.approx(0.25)
    assert est.age_weight(270) == pytest.approx(0.125)
    assert est.age_weight(271) == 0.0
    assert est.age_weight(-3) == 1.0
    e = estimates(ev("t", "diagnostic", 2, 2, days=90), ev("t", "diagnostic", 2, 0, days=300))["t"]
    assert e.w_total == pytest.approx(1.0) and e.n_answers == 2  # the 300-day-old answers are dropped


def test_partial_counts_half():
    e = estimates(Evidence("t", "diagnostic", TODAY, 1.5, 2))["t"]  # one correct + one partial
    assert e.w_correct == pytest.approx(1.5)


# ------------------------------------------------------------------ marks

def test_known_never_from_own_lesson_checks_alone():
    """Owner Q5: 8 correct lesson-check answers on every topic of a module and nothing else -> review_first (with a
    review quiz) or normal (without), never known; after one passed review (15 answers) -> known."""
    topics = ("a", "b", "c")
    checks = [ev(t, "lesson", 8, 8) for t in topics]
    es = estimates(*checks)
    assert all(es[t].n_ext == 0 for t in topics)
    assert mark_of(mod("m1", topics, has_review=True), es) == "review_first"
    assert mark_of(mod("m1", topics, has_review=False), es) == "normal"
    review = [ev(t, "test", 5, 5) for t in topics]  # the 15-question review, 5 per topic, all right
    es = estimates(*checks, *review)
    assert all(es[t].band == "strong" and es[t].n_ext == 5 for t in topics)
    assert mark_of(mod("m1", topics, has_review=True), es) == "known"


def test_known_never_from_the_diagnostic_alone():
    es = estimates(ev("a", "diagnostic", 8, 8))  # e.g. two forms of a four-item topic
    assert es["a"].band == "strong" and es["a"].n_ext == 8
    assert mark_of(mod("m1", ["a"], has_review=True), es) == "review_first"
    es = estimates(ev("a", "diagnostic", 8, 8), ev("a", "practice", 1, 1))
    assert mark_of(mod("m1", ["a"]), es) == "known"


def test_known_needs_two_external_answers_per_topic():
    es = estimates(ev("a", "lesson", 12, 12), ev("a", "practice", 1, 1))
    assert es["a"].band == "strong" and es["a"].n_ext == 1
    assert mark_of(mod("m1", ["a"]), es) == "normal"


def test_start_here_on_a_weak_topic_or_half_leaning_no():
    es = estimates(ev("a", "diagnostic", 2, 0), ev("b", "diagnostic", 8, 8))
    assert mark_of(mod("m1", ["a", "b"]), es) == "start_here"
    es = estimates(Evidence("no", "diagnostic", TODAY, 0.5, 2), ev("yes", "diagnostic", 2, 2),
                   ev("mid", "diagnostic", 2, 1))
    assert (es["no"].band, es["no"].lean) == ("mixed", "no") and es["yes"].lean == "yes" and es["mid"].lean is None
    assert mark_of(mod("m1", ["no", "yes"]), es) == "start_here"        # 1 of 2 «скорее нет»
    assert mark_of(mod("m1", ["no", "yes", "mid"]), es) == "normal"     # 1 of 3


def test_unknown_and_topicless_modules_are_normal():
    assert mark_of(mod("m1", ["a"]), {}) == "normal"
    assert mark_of(mod("m1", []), {}) == "normal"


def test_a_module_without_primary_topics_is_topicless():
    """The builder sees primary links only (the service passes them); a weak secondary topic changes nothing."""
    es = estimates(ev("a", "diagnostic", 2, 0))
    plan = build_plan([mod("m1", [])], es, {}, today=TODAY, exam_date=None, weekly_minutes=None, mock_minutes=0)
    assert plan.modules[0].mark == "normal" and "first_item_id" not in plan.modules[0].reason


def test_start_here_points_at_the_first_primary_lesson_of_a_weak_topic():
    es = estimates(ev("a", "diagnostic", 2, 0), ev("b", "diagnostic", 2, 0))
    m = mod("m1", ["a", "b"], first_items={"a": (3, "i3"), "b": (2, "i2")})
    plan = build_plan([m], es, {}, today=TODAY, exam_date=None, weekly_minutes=None, mock_minutes=0)
    assert plan.modules[0].mark == "start_here" and plan.modules[0].reason["first_item_id"] == "i2"
    assert plan.modules[0].reason["weak"] == ["a", "b"]


# ------------------------------------------------------------------ order and prerequisites

def test_start_here_first_in_its_stage_by_weak_weight():
    es = estimates(ev("a", "diagnostic", 2, 0), ev("b", "diagnostic", 2, 0))
    mods = [mod("m1", []), mod("m2", ["a"]), mod("m3", ["b"]), mod("m4", [], group=(0, 1, "s2"))]
    plan = build_plan(mods, es, {"a": 2.0, "b": 6.6}, today=TODAY, exam_date=None, weekly_minutes=None,
                      mock_minutes=0)
    assert [m.module_id for m in plan.modules] == ["m3", "m2", "m1", "m4"]  # stage 2 stays after stage 1
    assert [m.position for m in plan.modules] == [1, 2, 3, 4]


def test_prerequisite_order_is_kept():
    es = estimates(ev("b", "diagnostic", 2, 0))
    # m2 (start_here) depends on m1: m1 still comes first
    mods = [mod("m1", ["a"]), mod("m2", ["b"], prereqs={"m1"})]
    plan = build_plan(mods, es, {}, today=TODAY, exam_date=None, weekly_minutes=None, mock_minutes=0)
    assert [m.module_id for m in plan.modules] == ["m1", "m2"]
    # a dependant earlier in the course than its prerequisite is still placed after it
    mods = [mod("m1", ["b"], prereqs={"m2"}), mod("m2", [])]
    plan = build_plan(mods, es, {}, today=TODAY, exam_date=None, weekly_minutes=None, mock_minutes=0)
    assert [m.module_id for m in plan.modules] == ["m2", "m1"]


def test_a_prerequisite_of_a_start_here_module_is_never_known():
    es = estimates(ev("a", "diagnostic", 8, 8), ev("a", "practice", 2, 2), ev("b", "diagnostic", 2, 0))
    mods = [mod("m1", ["a"], has_review=True), mod("m2", ["b"], prereqs={"m1"})]
    plan = {m.module_id: m.mark for m in build_plan(mods, es, {}, today=TODAY, exam_date=None,
                                                    weekly_minutes=None, mock_minutes=0).modules}
    assert plan == {"m1": "review_first", "m2": "start_here"}
    mods = [mod("m1", ["a"]), mod("m2", ["b"])]  # no dependency: m1 is known
    plan = {m.module_id: m.mark for m in build_plan(mods, es, {}, today=TODAY, exam_date=None,
                                                    weekly_minutes=None, mock_minutes=0).modules}
    assert plan["m1"] == "known"


def test_overridden_modules_keep_the_students_mark():
    es = estimates(ev("a", "diagnostic", 8, 8), ev("a", "practice", 2, 2))
    plan = build_plan([mod("m1", ["a"], override="normal")], es, {}, today=TODAY, exam_date=None,
                      weekly_minutes=None, mock_minutes=0)
    assert plan.modules[0].mark == "normal" and plan.modules[0].overridden


# ------------------------------------------------------------------ time budget

def _budget_world():
    es = estimates(ev("weak", "diagnostic", 2, 0),
                   ev("likely1", "diagnostic", 2, 2), ev("likely2", "diagnostic", 2, 2),
                   ev("half", "diagnostic", 2, 1))
    mods = [mod("m1", ["weak"], minutes=100), mod("m2", ["likely1"], minutes=100),
            mod("m3", ["likely2"], minutes=100), mod("m4", ["unk"], minutes=100), mod("m5", [], minutes=100),
            mod("m6", ["half"], minutes=100)]
    return es, mods


def test_optional_cut_never_touches_start_here_unknown_or_topicless():
    es, mods = _budget_world()
    weights = {"likely1": 6.0, "likely2": 2.0, "half": 1.0}
    # 2 weeks + 1 day at 200 min/week = 228 min; needed 600 + 0 mocks
    plan = build_plan(mods, es, weights, today=TODAY, exam_date=TODAY + timedelta(days=15), weekly_minutes=100,
                      mock_minutes=0)
    marks = {m.module_id: m.mark for m in plan.modules}
    assert marks["m1"] == "start_here" and marks["m4"] == "normal" and marks["m5"] == "normal"
    assert marks["m2"] == "optional" and marks["m3"] == "optional" and marks["m6"] == "optional"
    assert plan.fits is False and plan.needed_minutes == 300 and plan.available_minutes == 214


def test_optional_cut_lightest_first_and_stops_when_it_fits():
    es, mods = _budget_world()
    weights = {"likely1": 6.0, "likely2": 2.0, "half": 1.0}
    # available 70 days x 50/7 = 500: one cut is enough (the lightest: m6, weight 1)
    plan = build_plan(mods, es, weights, today=TODAY, exam_date=TODAY + timedelta(days=70), weekly_minutes=50,
                      mock_minutes=0)
    marks = {m.module_id: m.mark for m in plan.modules}
    assert marks["m6"] == "optional" and marks["m3"] == "normal" and marks["m2"] == "normal"
    assert plan.fits is True and plan.needed_minutes == 500 and plan.weeks_left == 10


def test_review_first_costs_twenty_minutes_and_mocks_count():
    es = estimates(ev("a", "diagnostic", 2, 2))
    plan = build_plan([mod("m1", ["a"], minutes=90, has_review=True)], es, {}, today=TODAY,
                      exam_date=TODAY + timedelta(days=100), weekly_minutes=None, mock_minutes=215)
    assert plan.modules[0].mark == "review_first"
    assert plan.needed_minutes == ids.REVIEW_FIRST_MINUTES + 3 * 215
    assert plan.weekly_minutes_assumed and plan.available_minutes == round(100 * 240 / 7)


def test_fewer_than_two_weeks_marks_only_start_here():
    es, mods = _budget_world()
    plan = build_plan(mods, es, {}, today=TODAY, exam_date=TODAY + timedelta(days=13), weekly_minutes=600,
                      mock_minutes=0)
    marks = {m.module_id: m.mark for m in plan.modules}
    assert plan.focus_mocks and plan.weeks_left == 1
    assert marks["m1"] == "start_here"
    assert {marks[k] for k in ("m2", "m3", "m4", "m6")} == {"optional"}
    assert marks["m5"] == "normal"  # a topic-less (strategy) module is never demoted


def test_no_exam_date_no_budget():
    es, mods = _budget_world()
    plan = build_plan(mods, es, {}, today=TODAY, exam_date=None, weekly_minutes=None, mock_minutes=215)
    assert plan.fits is None and plan.available_minutes is None and plan.weeks_left is None
    assert "optional" not in {m.mark for m in plan.modules}


def test_known_and_optional_go_last_in_their_stage():
    es = estimates(ev("a", "diagnostic", 8, 8), ev("a", "practice", 2, 2))
    plan = build_plan([mod("m1", ["a"]), mod("m2", [])], es, {}, today=TODAY, exam_date=None, weekly_minutes=None,
                      mock_minutes=0)
    assert [(m.module_id, m.mark) for m in plan.modules] == [("m2", "normal"), ("m1", "known")]


def test_marks_are_valid_values():
    from app.lms.plans.models import MARKS

    assert set(ids.MARK_ORDER) == set(MARKS) and set(build.__all__) >= {"build_plan", "mark_of"}
