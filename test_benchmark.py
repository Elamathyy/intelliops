import json
import unittest
from pathlib import Path

from benchmark import forecast


class DemandTests(unittest.TestCase):
    def test_future_counts_are_unavailable(self):
        history = list(range(100))
        calendar = [0] * 107
        self.assertEqual(
            forecast(history, calendar, 100),
            forecast(history + [999999] * 7, calendar, 100),
        )

    def test_published_scores(self):
        html = Path(__file__).with_name("index.html").read_text(encoding="utf8")
        rows = json.loads(html.split('id="rides">')[1].split("</script>")[0])
        self.assertEqual(len(rows), 364)
        for i in range(7, len(rows)):
            self.assertEqual(rows[i][2], rows[i - 7][1])
        errors = [sum(abs(r[1] - r[c]) for r in rows) for c in (2, 3)]
        self.assertEqual(round(100 * (1 - errors[1] / errors[0]), 1), 17.0)
