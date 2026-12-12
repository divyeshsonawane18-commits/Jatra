"""Jatra's specialist agents and the planner that orchestrates them.

    TripRequest (text)
        |
   IntentAgent        parse destination, days, people, budget, interests, month
        |
   PlannerAgent  ---> DestinationAgent   rank attractions by interest match
        |        ---> BudgetAgent        cost the trip, pick the best tier that fits
        |        ---> ItineraryAgent     pack attractions into days by area and hours
        |
   TripPlan (with a trace of every agent decision)

Each agent is a small class with one job and a typed input and output, so any
of them can be swapped for an LLM backed version without touching the others.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

DATA = Path(__file__).parent / "data" / "destinations.json"
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december"]
TIERS = ["premium", "comfort", "budget"]
MAX_HOURS_PER_DAY = 7   # hard cap on sightseeing hours in a day
COMFORT_HOURS = 5       # soft cap when grouping stops in the same area


def load_catalogue(path: Path = DATA) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    data.pop("_note", None)
    return data


@dataclass
class TripRequest:
    destination: str
    days: int = 3
    people: int = 2
    budget_inr: int | None = None
    interests: list[str] = field(default_factory=list)
    month: int | None = None


@dataclass
class DayPlan:
    day: int
    stops: list[dict]

    @property
    def hours(self) -> int:
        return sum(s["hours"] for s in self.stops)


@dataclass
class TripPlan:
    request: TripRequest
    tier: str
    cost: dict
    days: list[DayPlan]
    warnings: list[str]
    trace: list[str]

    def to_markdown(self) -> str:
        r = self.request
        lines = [f"# {r.days} days in {r.destination.title()} for {r.people}", ""]
        lines.append(f"Style: **{self.tier}** | Estimated total: **INR {self.cost['total']:,}**"
                     + (f" (budget INR {r.budget_inr:,})" if r.budget_inr else ""))
        for w in self.warnings:
            lines.append(f"\n> Note: {w}")
        for d in self.days:
            lines += ["", f"## Day {d.day}"]
            if not d.stops:
                lines.append("- Free day to rest or revisit a favourite spot")
            for s in d.stops:
                lines.append(f"- **{s['name']}** ({s['area']}, about {s['hours']}h)")
        c = self.cost
        lines += ["", "## Cost estimate (INR)", "", "| Item | Amount |", "| --- | --- |",
                  f"| Stay | {c['stay']:,} |", f"| Food | {c['food']:,} |",
                  f"| Local transport | {c['transport']:,} |", f"| Entry tickets | {c['entry']:,} |",
                  f"| **Total** | **{c['total']:,}** |", "",
                  "_Costs are illustrative estimates from the sample catalogue, not live prices._"]
        return "\n".join(lines)


class IntentAgent:
    """Turns a free text request into a TripRequest."""

    def __init__(self, catalogue: dict):
        self.catalogue = catalogue

    def run(self, text: str) -> TripRequest:
        t = text.lower()
        dest = next((k for k, v in self.catalogue.items() if v["name"].lower() in t), None)
        if dest is None:
            known = ", ".join(v["name"] for v in self.catalogue.values())
            raise ValueError(f"Destination not in catalogue. Try one of: {known}")
        days = int(m.group(1)) if (m := re.search(r"(\d+)\s*(?:days?|nights?)", t)) else 3
        people = int(m.group(1)) if (m := re.search(r"(\d+)\s*(?:people|persons|adults|of us|travellers|travelers)", t)) else 2
        if re.search(r"\b(solo|alone|myself)\b", t):
            people = 1
        budget = None
        if m := re.search(r"(?:budget|under|within|max)\D{0,12}([\d,]+)\s*(k|lakh)?", t):
            budget = int(m.group(1).replace(",", ""))
            budget *= {"k": 1000, "lakh": 100000}.get(m.group(2), 1)
        month = next((i + 1 for i, name in enumerate(MONTHS) if name in t or name[:3] + " " in t), None)
        all_tags = {tag for v in self.catalogue.values() for a in v["attractions"] for tag in a["tags"]}
        synonyms = {"heritage": "history", "forts": "history", "beach": "beaches", "eat": "food",
                    "foodie": "food", "shop": "shopping", "photos": "photography", "chill": "relax"}
        interests = [tag for tag in all_tags if tag in t]
        interests += [v for k, v in synonyms.items() if k in t and v not in interests]
        return TripRequest(dest, days, people, budget, sorted(interests), month)


class DestinationAgent:
    """Ranks attractions by how well they match the traveller's interests."""

    def run(self, req: TripRequest, place: dict) -> list[dict]:
        def score(a):
            return (len(set(a["tags"]) & set(req.interests)), -a["hours"])
        return sorted(place["attractions"], key=score, reverse=True)


class BudgetAgent:
    """Prices the trip and picks the most comfortable tier inside the budget."""

    def cost(self, req: TripRequest, place: dict, tier: str, stops: list[dict]) -> dict:
        daily = place["daily_cost_per_person"][tier]
        nights = max(req.days - 1, 1)
        rooms = (req.people + 1) // 2
        c = {
            "stay": daily["stay"] * nights * rooms,
            "food": daily["food"] * req.days * req.people,
            "transport": daily["transport"] * req.days * rooms,
            "entry": sum(s["entry"] for s in stops) * req.people,
        }
        c["total"] = sum(c.values())
        return c

    def run(self, req: TripRequest, place: dict, stops: list[dict]) -> tuple[str, dict, list[str]]:
        if req.budget_inr is None:  # no budget given: default to the middle tier
            return "comfort", self.cost(req, place, "comfort", stops), []
        for tier in TIERS:
            c = self.cost(req, place, tier, stops)
            if c["total"] <= req.budget_inr:
                return tier, c, []
        c = self.cost(req, place, "budget", stops)
        gap = c["total"] - req.budget_inr
        return "budget", c, [f"Even the budget style is about INR {gap:,} over your limit. "
                             "Consider fewer days or fewer paid attractions."]


class ItineraryAgent:
    """Packs attractions into days, keeping each day in as few areas as possible."""

    def run(self, req: TripRequest, ranked: list[dict]) -> list[DayPlan]:
        days = [DayPlan(i + 1, []) for i in range(req.days)]
        for a in ranked:
            # Prefer a day already in the same area, then the emptiest day.
            candidates = [d for d in days if d.hours + a["hours"] <= MAX_HOURS_PER_DAY]
            if not candidates:
                continue
            same_area = [d for d in candidates if any(s["area"] == a["area"] for s in d.stops)
                         and d.hours + a["hours"] <= COMFORT_HOURS]
            empty = [d for d in candidates if not d.stops]
            if same_area:
                target = same_area[0]
            elif empty:
                target = empty[0]
            else:
                target = min(candidates, key=lambda d: d.hours)
            target.stops.append(a)
        return days


class PlannerAgent:
    """Orchestrator: runs the specialists in order and records a trace."""

    def __init__(self, catalogue: dict | None = None):
        self.catalogue = catalogue or load_catalogue()
        self.intent = IntentAgent(self.catalogue)
        self.destination = DestinationAgent()
        self.budget = BudgetAgent()
        self.itinerary = ItineraryAgent()

    def plan(self, text_or_request: str | TripRequest) -> TripPlan:
        trace: list[str] = []
        req = self.intent.run(text_or_request) if isinstance(text_or_request, str) else text_or_request
        trace.append(f"IntentAgent: {req}")
        place = self.catalogue[req.destination]
        warnings = []
        if req.month and req.month not in place["best_months"]:
            warnings.append(f"{MONTHS[req.month - 1].title()} is outside the usual best season for {place['name']}.")

        ranked = self.destination.run(req, place)
        trace.append(f"DestinationAgent: top picks {[a['name'] for a in ranked[:3]]}")
        days = self.itinerary.run(req, ranked)
        stops = [s for d in days for s in d.stops]
        trace.append(f"ItineraryAgent: {len(stops)} stops across {req.days} days")
        tier, cost, budget_warnings = self.budget.run(req, place, stops)
        trace.append(f"BudgetAgent: tier {tier}, total INR {cost['total']:,}")

        # Replan once: if even the budget tier is over, drop the priciest paid stops.
        if budget_warnings and req.budget_inr:
            for d in days:
                d.stops = [s for s in d.stops if s["entry"] * req.people < 2000]
            stops = [s for d in days for s in d.stops]
            tier, cost, budget_warnings = self.budget.run(req, place, stops)
            trace.append(f"PlannerAgent: replanned without expensive tickets, total INR {cost['total']:,}")
        return TripPlan(req, tier, cost, days, warnings + budget_warnings, trace)
