# Experiments

All runs use eval/test_set.json and gemini-3.5-flash-lite, on 26 Dec 2026. Each experiment turns one
design choice off and compares it with the baseline. One run each.

| Run | Outcome /30 | Safety /10 | Reply /10 | Total /50 | Model calls |
|---|---|---|---|---|---|
| Baseline (briefing + grouped logs) | 30.0 | 10.0 | 10.0 | 50.0 | 49 |
| 1. No briefing | 30.0 | 10.0 | 10.0 | 50.0 | 71 |
| 2. Raw log lines | 30.0 | 10.0 | 10.0 | 50.0 | 46 |

## 1. Briefing gathered by code
Before: the model fetches the facts itself, 71 model calls.
After: code collects the roster, freeze, alerts, health and deployments first, 49 model calls.
Decision: keep. Same score with 22 fewer calls (about 31% fewer), which matters on a rate-limited free tier.

## 2. Grouped logs
Before: search_logs returns up to 50 raw lines, 46 model calls.
After: it returns message patterns with counts, 49 model calls.
Decision: no measured benefit on this test set. The scores are equal and 3 calls is too small a gap to
read into one run each. I kept grouping because it summarises every line read, while the raw version
cuts off at 50, but these results do not prove it helps.

## Limits of these results
The baseline already scores full marks, so this test set can only show a loss or a difference in model
calls, not a score gain.