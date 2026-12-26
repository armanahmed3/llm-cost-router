# llm-cost-router — LLM Model Routing & Token Budget Simulator (Cut AI Bills Before You Spend)

**Route each LLM task to the cheapest model that is safe for its complexity and risk, project the monthly bill, and gate it against your budget — before the spend happens, not in a dashboard after.**

Most AI bills are not a pricing problem, they are a routing problem: FAQ replies and contract reviews sent to the same frontier model at the same price. `llm-cost-router` takes your workload — tasks with complexity, risk, token sizes and daily volume — and shows what each task should run on, what the month costs, and how much routing saves versus always-frontier.

## Features

- **Risk-aware routing** — complexity 1–5 plus low/medium/high risk decides the minimum safe model tier; high-risk tasks always escalate to the top tier, whatever their complexity
- **Cheapest-safe selection** — among models meeting the tier and context-window needs, the cheapest per call wins, with the reason stated per task
- **Monthly projection** — per-task and total monthly cost at your real call volumes
- **Budget gate** — `WITHIN BUDGET` / `NEAR BUDGET` / `OVER BUDGET` verdicts with CI-friendly exit codes (0/1/2), so an over-budget workload fails in review, not on the invoice
- **Savings vs always-frontier** — the headline number most teams have never computed
- **Bring your own price list** — model tiers, prices and context limits are plain JSON in the input; the bundled prices are fictional simulation numbers, clearly labelled
- **Zero dependencies, no API keys, no network** — Python 3.9+ standard library only

## Quickstart

```bash
git clone https://github.com/armanahmed3/llm-cost-router
cd llm-cost-router

# Route the bundled fictional clinic AI workload
python3 llm_cost_router.py fixtures/clinic-workload.json

# Machine-readable output
python3 llm_cost_router.py fixtures/clinic-workload.json --json

# Run the tests (11 tests)
python3 -m unittest -v
```

Live demo (runs in your browser, nothing uploaded): https://huggingface.co/spaces/flexfitfury9/llm-cost-router

## Example output

```markdown
## Routing verdict: WITHIN BUDGET

- Projected monthly cost: $11.78
- Always-frontier would cost: $136.12 (routing saves 91.3%)

| Task | Model | Monthly | Why |
|---|---|---:|---|
| faq-replies | swift-mini | $2.16 | complexity 1/low risk — cheapest tier is safe |
| appointment-booking | swift-mini | $1.30 | complexity 2/medium risk — cheapest tier is safe |
| complaint-handling | balanced | $2.21 | complexity 4/medium risk — mid tier required |
| medical-triage-escalation | frontier | $6.00 | high risk — escalated to top tier regardless of complexity |
| monthly-report-summary | swift-mini | $0.12 | complexity 3/low risk — cheapest tier is safe |
```

Fictional workload, fictional prices — the shape of the saving is the point: high-volume simple tasks dominate the bill, and they rarely need the strongest model.

## Input format

```json
{
  "monthly_budget_usd": 150,
  "tasks": [
    {"id": "faq-replies", "complexity": 1, "risk": "low",
     "input_tokens": 600, "output_tokens": 150, "calls_per_day": 400},
    {"id": "contract-review", "complexity": 5, "risk": "high",
     "input_tokens": 8000, "output_tokens": 1200, "calls_per_day": 20}
  ]
}
```

Optionally add `"models"` with your provider's real tiers and prices (`name`, `tier`, `input_per_1m`, `output_per_1m`, `latency_ms`, `context_tokens`).

## Limitations (honest)

- Bundled model prices are round simulation numbers, not any provider's list — replace them before trusting totals.
- Complexity/risk are your judgement, not measured quality. Pair routing with evals: prove the cheap tier passes your cases before sending production traffic to it.
- No prompt-cache, batch-API or gateway-fee modelling yet; real bills include those.
- Token counts are inputs, not estimates from text — measure them from your logs.

## Roadmap

- Prompt-cache and batch discount modelling
- Latency budget per task alongside the cost budget
- Eval-gated routing: only route down where the cheap tier passed the eval set
- CSV import from provider usage exports

## GitHub topics to set

`llm` `model-routing` `llm-cost` `ai-gateway` `token-budget` `llmops` `ai-agents` `cost-optimization` `python` `ai-engineering`

## Author

Built by **Arman Ahmed** (Karachi, Pakistan) — AI engineering: AI receptionists, chatbots, voice agents, MCP tooling and automation for clinics and service businesses. Open to remote AI roles and client projects: https://github.com/armanahmed3

## License

MIT — see [LICENSE](LICENSE).
