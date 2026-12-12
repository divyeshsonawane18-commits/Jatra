import pytest

from jatra import IntentAgent, PlannerAgent, TripRequest, load_catalogue
from jatra.agents import MAX_HOURS_PER_DAY

CAT = load_catalogue()


def test_intent_parses_request():
    r = IntentAgent(CAT).run("4 days in Jaipur in December for 3 people, budget 40k, love food and heritage")
    assert (r.destination, r.days, r.people, r.budget_inr, r.month) == ("jaipur", 4, 3, 40000, 12)
    assert r.interests == ["food", "history"]


def test_solo_and_lakh_budget():
    r = IntentAgent(CAT).run("5 days solo in Udaipur under 1 lakh")
    assert r.people == 1 and r.budget_inr == 100000


def test_unknown_destination_is_clear():
    with pytest.raises(ValueError, match="Try one of"):
        IntentAgent(CAT).run("2 days in Atlantis")


def test_interests_rank_first():
    plan = PlannerAgent().plan("2 days in Goa, beaches")
    first_day = [s["name"] for s in plan.days[0].stops]
    assert "Palolem beach day" in first_day


def test_days_respect_hour_cap_and_no_duplicates():
    plan = PlannerAgent().plan("3 days in Udaipur, history and views")
    names = [s["name"] for d in plan.days for s in d.stops]
    assert len(names) == len(set(names))
    assert all(d.hours <= MAX_HOURS_PER_DAY for d in plan.days)


def test_budget_agent_downgrades_tier():
    rich = PlannerAgent().plan("3 days in Goa for 2 people, budget 200000")
    tight = PlannerAgent().plan("3 days in Goa for 2 people, budget 25000")
    assert rich.tier == "premium"
    assert tight.tier in {"comfort", "budget"}
    assert tight.cost["total"] <= 25000


def test_impossible_budget_warns_and_replans():
    plan = PlannerAgent().plan("4 days in Jaipur for 4 people, budget 5000")
    assert any("over your limit" in w for w in plan.warnings)
    assert any("replanned" in t for t in plan.trace)


def test_off_season_warning():
    plan = PlannerAgent().plan("3 days in Goa in July")
    assert any("outside the usual best season" in w for w in plan.warnings)


def test_accepts_structured_request():
    plan = PlannerAgent().plan(TripRequest("udaipur", days=2, people=2, interests=["food"]))
    assert plan.tier == "comfort"
    assert "Day 2" in plan.to_markdown()
