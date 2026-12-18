# 🍱 CostBento

Local, exact-decimal API cost estimates and comparisons using completed task observations. Python 3.10+; standard library only. No requests to providers, keys, live price claims, or guessed Plus usage quota.

```sh
python costbento.py estimate --rates examples/rates.csv --usage examples/usage.csv --exclusive-buckets
python costbento.py compare --tasks examples/tasks.csv --plus-cost 133 --metered-cost 100 --currency CNY
python -m unittest -v
```

**Estimate:** rates are per explicitly stated 1, 1,000 or 1,000,000 tokens. Specify each applicable tier on usage rows; the tool does not infer thresholds. `input` means uncached input excluding both cache categories. The four buckets must be disjoint under your provider's billing scheme; normalize the raw export before passing `--exclusive-buckets`. Providers that apply cache-write as a *surcharge* rather than a separate bucket require prior normalization or are unsupported. Single currency; no FX, taxes or additional fees. Sample rates are fixtures, not a live price list.

**Compare:** use one row per paired task tried on both options, same completion criteria, same currency and matched measurement window. Enter actual spend attributable to each option (if using subscription cost, document what window it covers); a zero completion count yields null cost per completed task. An inconclusive task should not be marked completed.

**中文**：先确认计价单位，再把普通输入、输出、缓存读取、缓存写入换成互不重叠的计费桶，避免重复收费。不同档位在 CSV 手动标记。对比 Plus 时只用同一批实测任务和同一币种的实际支出，不推算 Plus 的 token 额度，也不宣称等价的质量或速度。

### 🎯 Spend scenario / 预算情景

```sh
python costbento.py estimate --rates examples/rates.csv --usage examples/usage.csv --exclusive-buckets --budget 133 --reserve 13
```

Estimates include a breakdown by model and tier. Optional budget and reserve
must use the rate card's currency. The scenario reports whether the observed
batch fits, the remaining spendable balance, and how many whole **identical**
batches fit. A zero-cost batch produces a `null` batch count, not unlimited throughput.

新增模型和档位小计。预算扣除预留后，按当前样本的账单估算还能容纳多少批**同样的用量**。
不预测用量变化、缓存命中率，也不代表订阅额度、API 限额或完成任务数量。
