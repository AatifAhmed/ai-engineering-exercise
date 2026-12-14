# Test fixtures

Small, hand-checkable inputs. Tests never read `data/` or call a model.

| File | What it is |
|---|---|
| `stats_oracle.json` | Reference values for `stats.py`, computed by the human with statsmodels, scipy and scikit-learn (`scripts/make_stats_oracle.py`). Read-only to the agent. |
| `items_small.jsonl`, `labels_small.jsonl` | Two real pairs (`p01`, `p03`) and their labels, for variant and transform tests. |
| `audit_small/` | A synthetic 20-pair audit set for the detection matrix: `items.jsonl`, `labels.jsonl`, `p1_vi.jsonl`, `p2_paraphrase.jsonl`. Each pair is one template ("fee *i* is $*i*", twin says $*i*+100), so every row can be checked by eye. P1 text contains Vietnamese letters (`dịch vụ`) so `english_only` triggers; pair `f20` is a rejected P1 row, as in the real data. 20 pairs keep every decision denominator at or above `min_exposure`, including for `coin_flip`. |
