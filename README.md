# Jatra

**A multi agent travel planner. Tell it your trip in plain words; four specialist agents, coordinated by a planner, return a day by day itinerary that fits your budget.**

![tests](https://github.com/divyeshsonawane18-commits/Jatra/actions/workflows/tests.yml/badge.svg)

*Jatra* (यात्रा) means journey. The project is a small, readable example of multi agent orchestration: each agent owns one decision, the planner sequences them, and every decision is written to a trace you can inspect.

## Architecture

```mermaid
flowchart TD
    U["'4 days in Jaipur in December,<br/>2 people, budget 40000, food and history'"] --> I[IntentAgent<br/>parse the request]
    I --> P[PlannerAgent<br/>orchestrator]
    P --> D[DestinationAgent<br/>rank places by interest]
    P --> T[ItineraryAgent<br/>pack days by area and hours]
    P --> B[BudgetAgent<br/>pick the best tier that fits]
    B -->|over budget| R[Replan: drop costly tickets]
    R --> B
    D & T & B --> O[Trip plan + agent trace]
```

| Agent | Job | Output |
| --- | --- | --- |
| IntentAgent | Reads destination, days, people, budget, month and interests from free text | `TripRequest` |
| DestinationAgent | Ranks attractions by interest match | ranked list |
| ItineraryAgent | Groups stops by area, caps hours per day, avoids repeats | `DayPlan` per day |
| BudgetAgent | Prices stay, food, transport and tickets; picks premium, comfort or budget | tier and cost |
| PlannerAgent | Runs the agents, adds season warnings, replans once if over budget | `TripPlan` + trace |

## Quick start

```bash
git clone https://github.com/divyeshsonawane18-commits/Jatra.git
cd Jatra
pip install -e .

jatra "4 days in Jaipur in December for 2 people, budget 40000, love food and history" --trace
jatra "3 days solo in Goa, beaches and food"
jatra "5 days in Udaipur under 1 lakh"
```

Optional: let Claude write a friendly intro on top of the plan (it is told to use only facts in the plan).

```bash
pip install -e ".[llm]"
export ANTHROPIC_API_KEY=your_key
jatra "3 days in Udaipur" --llm
```

## Sample output

```text
# 4 days in Jaipur for 2
Style: comfort | Estimated total: INR 27,380 (budget INR 40,000)

## Day 1
- Jantar Mantar (Old City, about 1h)
- City Palace (Old City, about 2h)
- Johari Bazaar street food walk (Old City, about 2h)

## Day 2
- Nahargarh Fort at sunset (Amer, about 2h)
- Amber Fort (Amer, about 3h)
...
## Agent trace
- IntentAgent: destination jaipur, 4 days, 2 people, budget 40000, interests food and history
- BudgetAgent: tier comfort, total INR 27,380
```

## Design notes

- **One decision per agent.** Each agent can be replaced with an LLM backed version without touching the others.
- **Traceable.** The planner logs what each agent decided, which makes the system easy to debug and evaluate.
- **Grounded.** The LLM is only allowed to describe the plan, never to add places or prices.
- **Honest data.** The catalogue (Jaipur, Goa, Udaipur) is a small sample. Costs are illustrative estimates, not live prices.

## Roadmap

- Live prices and opening hours through tool calls (hotel, rail and maps APIs)
- Travel time between areas when packing days
- More cities, loaded from a shared knowledge base

## About

Built by [Divyesh Sonawane](https://github.com/divyeshsonawane18-commits), AI Product Manager, with Claude as a pair programmer. MIT licensed.
