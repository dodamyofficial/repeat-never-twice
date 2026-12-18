# Repeat Never Twice — benchmark results

Generated: 2026-12-18T16:50:56+09:00
Dataset: {'tickets': 40, 'repeats': 12, 'seeds': 12, 'one_off': 16}

| Arm | Runs | Avg input tok | Avg output tok | Avg total tok | Avg LLM calls | Avg tool calls | Avg steps | Human steps | Autonomous accuracy | Final accuracy | Solved autonomously | Avg wall ms | Avg est. model ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| First time (day 0 — handbook only, human escalation) | 12 | 653 | 143 | 796 | 3.00 | 1.00 | 5.00 | 1.00 | 0% | 100% | 0% | 1285 | 6736 |
| Repeat — With Memory (Meko context_search) | 12 | 1850 | 199 | 2049 | 3.00 | 1.00 | 4.00 | 0.00 | 100% | 100% | 100% | 1571 | 15649 |
| Baseline — no Meko, archive stuffed (8k window) | 12 | 16436 | 199 | 16635 | 3.00 | 1.00 | 4.00 | 0.00 | 100% | 100% | 100% | 8 | 112890 |
| Baseline — no Meko, archive stuffed (32k window) | 12 | 20269 | 199 | 20468 | 3.00 | 1.00 | 4.00 | 0.00 | 100% | 100% | 100% | 10 | 138442 |
| Baseline — no Meko, archive stuffed (4k window, overflows) | 12 | 9839 | 211 | 10050 | 3.50 | 1.00 | 4.50 | 0.00 | 0% | 0% | 0% | 6 | 69109 |

- Token reduction (with memory vs 8k-window baseline): **87.7%**
- Token reduction (with memory vs 32k-window baseline): **90.0%**

Notes: tokens are counted with the repository's deterministic proxy tokenizer (`rnt.tokens.estimate_tokens`); wall ms is measured on this machine and includes the real Meko round-trip for the memory arm; est. model ms is `input/150 + output/60` tokens per second for a hosted model.
