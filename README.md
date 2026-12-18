# 🍱 CostBento

**Estimate metered AI costs with your rate card, or compare the cost of actual completed tasks.**

本地核算 API 费用，对比 Plus 和按量付费的实测任务。不会联网、读取账户或猜测订阅额度。

| Command | Inputs | Outputs |
| --- | --- | --- |
| `estimate` | Rate card and usage CSVs | Total and breakdown by task, billing bucket, model and tier |
| `estimate --budget …` | Same CSVs plus an optional reserve | Fit, remaining spendable balance and identical batches |
| `compare` | Paired task outcomes and observed spend | Completed task counts and cost per completed task |

## 🚀 Try it with sample data

Run from the repository root with Python **3.10+** (standard library only). Use `python3` if your shell does not provide `python`.

```sh
python costbento.py estimate --rates examples/rates.csv --usage examples/usage.csv --exclusive-buckets
python costbento.py estimate --rates examples/rates.csv --usage examples/usage.csv --exclusive-buckets --budget 133 --reserve 13
python costbento.py compare --tasks examples/tasks.csv --plus-cost 133 --metered-cost 100 --currency CNY
```

The fixture estimate is **CNY 3.774** before any extra fees. Reserving CNY 13 leaves CNY 120 spendable, enough for **31 complete batches** with identical rates and usage. In the paired example each option completed two of three tasks: CNY **66.50** per completed task for Plus and **50.00** for metered. These are sample values, not current plan prices or predictions.

## 📄 Bring your own CSV files

Use UTF-8, include all headers, and keep amounts in one currency. The tool uses decimal arithmetic and reports money as JSON strings.

| File | Required columns | How to fill it |
| --- | --- | --- |
| [Rates](examples/rates.csv) | `model,tier,currency,unit_tokens,input,output,cache_read,cache_write` | One row per model + tier; rates per 1, 1,000 or 1,000,000 tokens |
| [Usage](examples/usage.csv) | `task_id,model,tier,input,output,cache_read,cache_write` | Token counts as nonnegative integers; model + tier must match an exact rate |
| [Paired tasks](examples/tasks.csv) | `task_id,plus,metered` | One unique task per row with `yes`/`no` outcomes for both options |

### 1. Normalize token counts before estimating

Pass `--exclusive-buckets` **only after** confirming each token is billed in one bucket. If your logs include cached tokens in total input, remove those counts from the uncached bucket before calculating. Providers that charge cache writes as a surcharge instead of a separate bucket need prior normalization or are unsupported. Select applicable tiers yourself; CostBento does not infer context thresholds, convert currencies, or add tax/fees.

### 2. Budget against a real usage batch

Budget and reserve use the rate card's currency. The reserve is subtracted first, then the observed batch is priced against the remaining budget. A zero-cost batch produces `null` for the batch count. Lower cache hit rates, more output or a different tier can make the actual spend higher. Identical batches are not tasks, time windows or account limits.

### 3. Compare matched work, not quota figures

Try the same tasks under both options using the same acceptance criteria and measurement window. Count only verifiably completed tasks, and provide spend attributable to that window in the same currency. Zero completed tasks yields `null` cost per completed task. Speed and quality are separate from this cost metric.

中文提示：先拆开普通输入、缓存读写和输出，再算账，避免重复收费。比较 Plus 时用同一批任务、同一验收标准和同一币种的实测支出；不要用这个结果推算 Plus 的 token 配额。分享结果前，先去掉内部任务名、账号和账单标识。

## 🧪 Check locally

```sh
python -m unittest -v
```
