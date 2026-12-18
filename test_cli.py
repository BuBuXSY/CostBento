import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal

ENTRY = Path(__file__).with_name("costbento.py")
EXAMPLES = ENTRY.parent / "examples"

class CliTest(unittest.TestCase):
    def invoke(self, *args):
        return subprocess.run([sys.executable, str(ENTRY), *map(str, args)], capture_output=True, text=True)

    def estimate(self, rates, usage):
        return self.invoke("estimate", "--rates", rates, "--usage", usage, "--exclusive-buckets")

    def test_decimal_buckets(self):
        result = self.estimate(EXAMPLES / "rates.csv", EXAMPLES / "usage.csv")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(Decimal(report["total"]), Decimal("3.774"))
        self.assertEqual(Decimal(report["by_bucket"]["cache_read"]), Decimal("0.024"))

    def test_requires_billing_attestation(self):
        result = self.invoke("estimate", "--rates", EXAMPLES / "rates.csv", "--usage", EXAMPLES / "usage.csv")
        self.assertEqual(result.returncode, 2)
        self.assertIn("--exclusive-buckets", result.stderr)

    def test_comparison_reports_observed_tasks(self):
        result = self.invoke("compare", "--tasks", EXAMPLES / "tasks.csv", "--plus-cost", "133", "--metered-cost", "100", "--currency", "CNY")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["tasks_completed_by_both"], 1)
        self.assertEqual(report["plus"]["cost_per_completed_task"], "66.5")
        self.assertEqual(report["metered"]["cost_per_completed_task"], "50")

    def test_rejects_mixed_currencies_and_invalid_counts(self):
        with tempfile.TemporaryDirectory() as temp:
            rates = Path(temp) / "rates.csv"
            rates.write_text((EXAMPLES / "rates.csv").read_text().replace("long,CNY", "long,USD"), encoding="utf-8")
            self.assertEqual(self.estimate(rates, EXAMPLES / "usage.csv").returncode, 2)
            usage = Path(temp) / "usage.csv"
            usage.write_text((EXAMPLES / "usage.csv").read_text().replace("1000000,", "-2,"), encoding="utf-8")
            self.assertEqual(self.estimate(EXAMPLES / "rates.csv", usage).returncode, 2)

    def test_zero_completed_cost_is_null(self):
        with tempfile.TemporaryDirectory() as temp:
            tasks = Path(temp) / "tasks.csv"
            tasks.write_text("task_id,plus,metered\ntest,no,yes\n", encoding="utf-8")
            result = self.invoke("compare", "--tasks", tasks, "--plus-cost", 133, "--metered-cost", 100, "--currency", "CNY")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIsNone(json.loads(result.stdout)["plus"]["cost_per_completed_task"])

    def test_breakdown_and_budget_reserve(self):
        result = self.invoke("estimate", "--rates", EXAMPLES / "rates.csv", "--usage",
                             EXAMPLES / "usage.csv", "--exclusive-buckets", "--budget", "8", "--reserve", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["by_model_tier"][0]["tier"], "standard")
        self.assertEqual(Decimal(report["by_model_tier"][0]["total"]), Decimal("3.774"))
        self.assertEqual(report["scenario"]["whole_identical_batches"], 1)
        self.assertEqual(Decimal(report["scenario"]["remaining_after_observed_batch"]), Decimal("3.226"))

    def test_budget_declines_insufficient_funds_and_invalid_reserve(self):
        args = ("estimate", "--rates", EXAMPLES / "rates.csv", "--usage", EXAMPLES / "usage.csv", "--exclusive-buckets")
        result = self.invoke(*args, "--budget", "2")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(json.loads(result.stdout)["scenario"]["observed_batch_fits"])
        self.assertEqual(self.invoke(*args, "--budget", "2", "--reserve", "3").returncode, 2)
        self.assertEqual(self.invoke(*args, "--reserve", "1").returncode, 2)

    def test_zero_cost_batch_does_not_claim_infinite_throughput(self):
        with tempfile.TemporaryDirectory() as temp:
            usage = Path(temp) / "usage.csv"
            usage.write_text("task_id,model,tier,input,output,cache_read,cache_write\ncheck,example,standard,0,0,0,0\n", encoding="utf-8")
            result = self.invoke("estimate", "--rates", EXAMPLES / "rates.csv", "--usage", usage, "--exclusive-buckets", "--budget", "10")
            self.assertIsNone(json.loads(result.stdout)["scenario"]["whole_identical_batches"])

if __name__ == "__main__":
    unittest.main()
