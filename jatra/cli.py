"""Jatra command line.

  jatra "4 days in Jaipur in December for 2 people, budget 40000, love food and history"
  jatra "3 days solo in Goa, beaches and food" --trace
  jatra "5 days in Udaipur" --llm    # Claude writes a friendly summary on top of the plan
"""

from __future__ import annotations

import argparse
import os

from .agents import PlannerAgent

SUMMARY_PROMPT = """You are Jatra, a warm Indian travel companion.
Write a short, friendly intro (under 80 words) for this trip plan.
Use only the facts in the plan. Do not add places, prices or opening times.

{plan}"""


def llm_summary(plan_md: str) -> str:
    import anthropic  # optional dependency
    client = anthropic.Anthropic()
    msg = client.messages.create(
        model=os.environ.get("JATRA_MODEL", "claude-sonnet-5-5"),
        max_tokens=300,
        messages=[{"role": "user", "content": SUMMARY_PROMPT.format(plan=plan_md)}],
    )
    return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="jatra", description="Multi agent travel planner")
    p.add_argument("request", help="Your trip in plain words")
    p.add_argument("--trace", action="store_true", help="Show what each agent decided")
    p.add_argument("--llm", action="store_true", help="Add a Claude written intro")
    args = p.parse_args(argv)

    plan = PlannerAgent().plan(args.request)
    md = plan.to_markdown()
    if args.llm:
        md = llm_summary(md) + "\n\n" + md
    print(md)
    if args.trace:
        print("\n## Agent trace\n")
        print("\n".join(f"- {t}" for t in plan.trace))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
