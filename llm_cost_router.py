#!/usr/bin/env python3
"""llm-cost-router — route each LLM task to the cheapest model that is safe
for it, and gate the monthly bill before the spend happens.

Pure Python standard library. No API keys, no network. Model prices below are
fictional round numbers for simulation — replace them with your provider's
real price list before trusting the totals.

Input JSON shape:
{
  "monthly_budget_usd": 150,
  "tasks": [{"id": "faq-replies", "complexity": 1, "risk": "low",
             "input_tokens": 600, "output_tokens": 150, "calls_per_day": 400},
            {"id": "contract-review", "complexity": 5, "risk": "high",
             "input_tokens": 8000, "output_tokens": 1200, "calls_per_day": 20}]
}

Routing rule (explainable): a task needs a minimum quality tier from its
complexity (1-5) and risk. Route to the cheapest model meeting that tier.
High-risk tasks always escalate to the top tier, whatever the complexity.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field

# Fictional simulation prices, USD per 1M tokens. NOT any real provider's list.
DEFAULT_MODELS = [
    {"name": "swift-mini", "tier": 1, "input_per_1m": 0.15, "output_per_1m": 0.60,
     "latency_ms": 400, "context_tokens": 128_000},
    {"name": "balanced", "tier": 2, "input_per_1m": 1.00, "output_per_1m": 4.00,
     "latency_ms": 900, "context_tokens": 200_000},
    {"name": "frontier", "tier": 3, "input_per_1m": 5.00, "output_per_1m": 20.00,
     "latency_ms": 1800, "context_tokens": 400_000},
]
DAYS_PER_MONTH = 30


def required_tier(complexity, risk):
    """Minimum model tier (1-3) a task needs."""
    if risk == "high":
        return 3
    if complexity >= 4 or risk == "medium" and complexity >= 3:
        return 2 if complexity < 5 else 3
    return 1


def call_cost(model, input_tokens, output_tokens):
    return (input_tokens * model["input_per_1m"]
            + output_tokens * model["output_per_1m"]) / 1_000_000


@dataclass
class RouteResult:
    task_id: str
    model: str
    tier: int
    reason: str
    cost_per_call: float
    monthly_cost: float
    frontier_monthly_cost: float


@dataclass
class RoutingReport:
    verdict: str
    routes: list = field(default_factory=list)
    monthly_total: float = 0.0
    always_frontier_monthly: float = 0.0
    savings_pct: float = 0.0
    budget_usd: float = 0.0
    reasons: list = field(default_factory=list)

    def to_dict(self):
        return {
            "verdict": self.verdict,
            "monthly_total_usd": round(self.monthly_total, 2),
            "always_frontier_monthly_usd": round(self.always_frontier_monthly, 2),
            "savings_vs_always_frontier_pct": round(self.savings_pct, 1),
            "monthly_budget_usd": self.budget_usd,
            "routes": [
                {"task": r.task_id, "model": r.model, "tier": r.tier,
                 "reason": r.reason, "cost_per_call_usd": round(r.cost_per_call, 6),
                 "monthly_cost_usd": round(r.monthly_cost, 2)}
                for r in self.routes
            ],
            "reasons": self.reasons,
        }


def route_tasks(tasks, monthly_budget_usd, models=None):
    models = sorted(models or DEFAULT_MODELS, key=lambda m: m["tier"])
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("tasks must be a non-empty list")
    frontier = models[-1]
    routes, reasons = [], []
    for task in tasks:
        for key in ("id", "complexity", "input_tokens", "output_tokens", "calls_per_day"):
            if key not in task:
                raise ValueError(f"task missing '{key}': {task!r}")
        complexity = int(task["complexity"])
        if not 1 <= complexity <= 5:
            raise ValueError(f"complexity must be 1-5: {task!r}")
        risk = str(task.get("risk", "low")).lower()
        if risk not in ("low", "medium", "high"):
            raise ValueError(f"risk must be low/medium/high: {task!r}")
        in_tok, out_tok = int(task["input_tokens"]), int(task["output_tokens"])
        calls = float(task["calls_per_day"])
        if in_tok < 0 or out_tok < 0 or calls < 0:
            raise ValueError(f"tokens/calls cannot be negative: {task!r}")
        tier_needed = required_tier(complexity, risk)
        eligible = [m for m in models
                    if m["tier"] >= tier_needed
                    and m["context_tokens"] >= in_tok + out_tok]
        if not eligible:
            raise ValueError(f"no model fits task {task['id']} "
                             f"(tier {tier_needed}, {in_tok + out_tok} tokens)")
        chosen = min(eligible, key=lambda m: call_cost(m, in_tok, out_tok))
        if risk == "high":
            reason = "high risk — escalated to top tier regardless of complexity"
        elif chosen["tier"] == 1:
            reason = f"complexity {complexity}/{risk} risk — cheapest tier is safe"
        elif complexity >= 5:
            reason = "complexity 5 — needs the strongest reasoning tier"
        else:
            reason = f"complexity {complexity}/{risk} risk — mid tier required"
        per_call = call_cost(chosen, in_tok, out_tok)
        routes.append(RouteResult(
            task_id=str(task["id"]), model=chosen["name"], tier=chosen["tier"],
            reason=reason, cost_per_call=per_call,
            monthly_cost=per_call * calls * DAYS_PER_MONTH,
            frontier_monthly_cost=call_cost(frontier, in_tok, out_tok)
            * calls * DAYS_PER_MONTH))

    total = sum(r.monthly_cost for r in routes)
    frontier_total = sum(r.frontier_monthly_cost for r in routes)
    savings = 100.0 * (frontier_total - total) / frontier_total if frontier_total else 0.0
    budget = float(monthly_budget_usd or 0)
    if budget and total > budget:
        verdict = "OVER BUDGET"
        reasons.append(f"projected ${total:,.2f}/month exceeds the ${budget:,.2f} "
                       "budget gate — cut calls, shrink prompts, or raise the budget "
                       "before this ships")
    elif budget and total > 0.85 * budget:
        verdict = "NEAR BUDGET"
        reasons.append(f"projected ${total:,.2f}/month is within 15% of the "
                       f"${budget:,.2f} budget — one traffic spike breaks it")
    else:
        verdict = "WITHIN BUDGET"
        reasons.append(f"projected ${total:,.2f}/month"
                       + (f" against a ${budget:,.2f} budget" if budget else ""))
    reasons.append(f"routing saves {savings:.1f}% vs sending every task to "
                   f"{frontier['name']} (${frontier_total:,.2f}/month)")
    return RoutingReport(verdict, routes, total, frontier_total, savings, budget, reasons)


def render_markdown(report):
    d = report.to_dict()
    lines = [f"## Routing verdict: {d['verdict']}", "",
             f"- Projected monthly cost: ${d['monthly_total_usd']:,.2f}",
             f"- Always-frontier would cost: ${d['always_frontier_monthly_usd']:,.2f} "
             f"(routing saves {d['savings_vs_always_frontier_pct']}%)", "",
             "| Task | Model | Monthly | Why |", "|---|---|---:|---|"]
    for r in d["routes"]:
        lines.append(f"| {r['task']} | {r['model']} | ${r['monthly_cost_usd']:,.2f} "
                     f"| {r['reason']} |")
    lines += ["", "### Notes"] + [f"- {r}" for r in d["reasons"]]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Route LLM tasks by cost, quality and budget.")
    parser.add_argument("file", help="JSON file with 'tasks' and 'monthly_budget_usd'")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    with open(args.file, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict) or "tasks" not in data:
        parser.error("input JSON must have a 'tasks' key")
    report = route_tasks(data["tasks"], data.get("monthly_budget_usd", 0),
                         data.get("models"))
    print(json.dumps(report.to_dict(), indent=2) if args.json else render_markdown(report))
    return {"WITHIN BUDGET": 0, "NEAR BUDGET": 1, "OVER BUDGET": 2}[report.verdict]


if __name__ == "__main__":
    sys.exit(main())
