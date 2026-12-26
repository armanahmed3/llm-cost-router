import json
import os
import unittest

from llm_cost_router import route_tasks, required_tier, call_cost, render_markdown, DEFAULT_MODELS

HERE = os.path.dirname(os.path.abspath(__file__))


def task(tid="t", complexity=1, risk="low", in_tok=500, out_tok=100, calls=100):
    return {"id": tid, "complexity": complexity, "risk": risk,
            "input_tokens": in_tok, "output_tokens": out_tok, "calls_per_day": calls}


class TestCostRouter(unittest.TestCase):
    def test_simple_task_routes_cheapest(self):
        r = route_tasks([task()], 1000)
        self.assertEqual(r.routes[0].model, "swift-mini")

    def test_high_risk_escalates_to_frontier(self):
        r = route_tasks([task(complexity=1, risk="high")], 10000)
        self.assertEqual(r.routes[0].model, "frontier")

    def test_complex_task_needs_stronger_tier(self):
        self.assertEqual(required_tier(5, "low"), 3)
        self.assertEqual(required_tier(4, "low"), 2)
        self.assertEqual(required_tier(1, "low"), 1)
        self.assertEqual(required_tier(3, "medium"), 2)

    def test_savings_vs_always_frontier(self):
        r = route_tasks([task(calls=1000)], 100000)
        self.assertGreater(r.savings_pct, 90)
        self.assertLess(r.monthly_total, r.always_frontier_monthly)

    def test_over_budget_verdict(self):
        r = route_tasks([task(complexity=5, calls=100000)], 10)
        self.assertEqual(r.verdict, "OVER BUDGET")

    def test_within_budget_verdict(self):
        r = route_tasks([task(calls=10)], 1000)
        self.assertEqual(r.verdict, "WITHIN BUDGET")

    def test_call_cost_math(self):
        model = DEFAULT_MODELS[0]
        self.assertAlmostEqual(call_cost(model, 1_000_000, 0), 0.15)

    def test_bad_complexity_rejected(self):
        with self.assertRaises(ValueError):
            route_tasks([task(complexity=9)], 100)

    def test_missing_field_rejected(self):
        with self.assertRaises(ValueError):
            route_tasks([{"id": "x"}], 100)

    def test_context_limit_skips_small_model(self):
        big = task(in_tok=150_000, out_tok=1000)
        r = route_tasks([big], 100000)
        self.assertNotEqual(r.routes[0].model, "swift-mini")

    def test_bundled_fixture(self):
        with open(os.path.join(HERE, "fixtures", "clinic-workload.json")) as fh:
            data = json.load(fh)
        r = route_tasks(data["tasks"], data["monthly_budget_usd"])
        self.assertEqual(len(r.routes), len(data["tasks"]))
        self.assertGreater(r.savings_pct, 0)
        self.assertIn("Routing verdict", render_markdown(r))


if __name__ == "__main__":
    unittest.main()
