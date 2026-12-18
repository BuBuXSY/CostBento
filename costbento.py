#!/usr/bin/env python3
"""Estimate local API invoices or compare observed costs by completed task."""
import argparse
import csv
from decimal import Decimal, InvalidOperation, ROUND_FLOOR, getcontext
import json
from pathlib import Path
import re
import sys

getcontext().prec = 48
BUCKETS = ("input", "output", "cache_read", "cache_write")
RATE_FIELDS = ("model", "tier", "currency", "unit_tokens", *BUCKETS)
USAGE_FIELDS = ("task_id", "model", "tier", *BUCKETS)
TASK_FIELDS = ("task_id", "plus", "metered")
MAX_ROWS = 100_000
MAX_CSV_BYTES = 16_000_000
TOKEN = re.compile(r"[0-9]{1,15}")
PRICE = re.compile(r"(?:[0-9]{1,15})(?:\.[0-9]{1,12})?")
VALID_UNITS = {1, 1000, 1_000_000}

def csv_rows(path, fields):
    if path.stat().st_size > MAX_CSV_BYTES:
        raise ValueError("CSV exceeds size limit")
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle, strict=True)
        actual = reader.fieldnames or []
        if len(actual) != len(fields) or set(actual) != set(fields):
            raise ValueError("unexpected CSV headers; expected " + ",".join(fields))
        for n, row in enumerate(reader, 1):
            if n > MAX_ROWS:
                raise ValueError("CSV row limit exceeded")
            if None in row or None in row.values() or any("\x00" in v for v in row.values()):
                raise ValueError(f"malformed CSV data row {n}")
            yield n, {k: v.strip() for k, v in row.items()}

def number(text, regex, kind):
    if not regex.fullmatch(text):
        raise ValueError(f"invalid {kind}")
    return Decimal(text)

def label(text):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./:+-]{0,79}", text):
        raise ValueError("invalid model, tier or task label")
    return text

def dec(text):
    return number(text, PRICE, "nonnegative decimal amount")

def yesno(text):
    if text not in {"yes", "no"}:
        raise ValueError("completed flags must be yes or no")
    return text == "yes"

def amount(value):
    return format(value, "f")

def estimate(rates_path, usage_path, budget=None, reserve=Decimal(0)):
    rates, currencies = {}, set()
    for _, row in csv_rows(rates_path, RATE_FIELDS):
        key = (label(row["model"]), label(row["tier"]))
        if key in rates:
            raise ValueError("duplicate model and tier in rate card")
        if not re.fullmatch(r"[A-Z]{3}", row["currency"]):
            raise ValueError("expected three-letter currency code")
        currencies.add(row["currency"])
        units = number(row["unit_tokens"], TOKEN, "unit_tokens")
        if units not in VALID_UNITS:
            raise ValueError("unit_tokens must be 1, 1000 or 1000000")
        rates[key] = {bucket: dec(row[bucket]) / units for bucket in BUCKETS}
    if len(currencies) != 1:
        raise ValueError("rate card must contain exactly one currency; no conversion is implied")
    total = Decimal(0)
    tasks, tiers = {}, {}
    buckets = dict.fromkeys(BUCKETS, Decimal(0))
    for n, row in csv_rows(usage_path, USAGE_FIELDS):
        task = label(row["task_id"])
        key = (label(row["model"]), label(row["tier"]))
        if key not in rates:
            raise ValueError(f"no matching rate for usage row {n}")
        subtotal = Decimal(0)
        for bucket in BUCKETS:
            cost = number(row[bucket], TOKEN, f"{bucket} token count") * rates[key][bucket]
            buckets[bucket] += cost
            subtotal += cost
        total += subtotal
        tiers[key] = tiers.get(key, Decimal(0)) + subtotal
        tasks[task] = tasks.get(task, Decimal(0)) + subtotal
    if not tasks:
        raise ValueError("usage file contains no task observations")
    report = {"currency": currencies.pop(), "total": amount(total),
              "by_task": {k: amount(v) for k, v in sorted(tasks.items())},
              "by_bucket": {k: amount(v) for k, v in buckets.items()},
              "by_model_tier": [{"model": model, "tier": tier, "total": amount(value)}
                                for (model, tier), value in sorted(tiers.items())],
              "basis": "Mutually exclusive billable buckets, before fees and tax."}
    if budget is not None:
        if reserve > budget:
            raise ValueError("reserve may not exceed budget")
        spendable = budget - reserve
        count = int((spendable / total).to_integral_value(rounding=ROUND_FLOOR)) if total else None
        report["scenario"] = {
            "budget": amount(budget), "reserve": amount(reserve), "spendable": amount(spendable),
            "remaining_after_observed_batch": amount(spendable - total),
            "observed_batch_fits": total <= spendable, "whole_identical_batches": count,
            "basis": "Identical batch, rates and cache mix; not a provider quota or prediction.",
        }
    return report


def compare(path, plus_cost, metered_cost, currency):
    tracked = {}
    for _, row in csv_rows(path, TASK_FIELDS):
        task = label(row["task_id"])
        if task in tracked:
            raise ValueError("duplicate comparison task")
        tracked[task] = (yesno(row["plus"]), yesno(row["metered"]))
    if not tracked:
        raise ValueError("comparison contains no task observations")
    plus_count = sum(x[0] for x in tracked.values())
    metered_count = sum(x[1] for x in tracked.values())
    def stats(cost, count):
        return {"observed_spend": amount(cost), "tasks_completed": count,
                "cost_per_completed_task": amount(cost / count) if count else None}
    return {"currency": currency, "tasks_attempted_per_option": len(tracked),
            "tasks_completed_by_both": sum(all(pair) for pair in tracked.values()),
            "plus": stats(plus_cost, plus_count), "metered": stats(metered_cost, metered_count),
            "basis": "Observed tasks and same-window spend only; no quota or quality inferred."}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    est = commands.add_parser("estimate")
    est.add_argument("--rates", required=True, type=Path)
    est.add_argument("--usage", required=True, type=Path)
    est.add_argument("--exclusive-buckets", required=True, action="store_true",
                     help="attest that input already excludes cache-read/write tokens")
    est.add_argument("--budget", help="optional spend cap, in rate-card currency")
    est.add_argument("--reserve", help="optional amount excluded from spendable budget")
    cmp = commands.add_parser("compare")
    cmp.add_argument("--tasks", required=True, type=Path)
    cmp.add_argument("--plus-cost", required=True)
    cmp.add_argument("--metered-cost", required=True)
    cmp.add_argument("--currency", required=True)
    args = parser.parse_args()
    try:
        if args.action == "estimate":
            if args.reserve is not None and args.budget is None:
                raise ValueError("--reserve requires --budget")
            budget = dec(args.budget) if args.budget is not None else None
            reserve = dec(args.reserve) if args.reserve is not None else Decimal(0)
            report = estimate(args.rates, args.usage, budget, reserve)
        else:
            if not re.fullmatch(r"[A-Z]{3}", args.currency):
                raise ValueError("expected three-letter currency code")
            report = compare(args.tasks, dec(args.plus_cost), dec(args.metered_cost), args.currency)
        print(json.dumps({"schema_version": 1, **report}, indent=2))
        return 0
    except (ValueError, InvalidOperation, OSError, csv.Error) as error:
        print(f"CostBento: {error}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
