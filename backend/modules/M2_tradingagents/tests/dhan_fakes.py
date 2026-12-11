"""Fake Dhan HTTP layer shared by the Dhan tests (no network)."""

import calendar
from datetime import date, timedelta

import pandas as pd

IST_SHIFT = 19800
FAKE_TOKEN = "eyJhbGciOiJIUzI1NiJ9.eyJkaGFuQ2xpZW50SWQiOiIxMDAwIn0.c2lnbmF0dXJlc2lnbmF0dXJl"


def epoch_ist_midnight(day: date) -> int:
    """Dhan stamps daily candles at IST midnight."""
    return calendar.timegm(day.timetuple()) - IST_SHIFT


def make_payload(from_date: date, to_exclusive: date, base: float = 1400.0) -> dict:
    days = pd.bdate_range(from_date, to_exclusive - timedelta(days=1))
    close = [base + (i % 25) * 0.7 for i in range(len(days))]
    return {
        "open": [round(c - 1, 2) for c in close], "high": [round(c + 2, 2) for c in close],
        "low": [round(c - 2, 2) for c in close], "close": [round(c, 2) for c in close],
        "volume": [1_000_000 + i for i in range(len(days))],
        "timestamp": [epoch_ist_midnight(d.date()) for d in days],
        "open_interest": [0] * len(days),
    }


class FakeResponse:
    def __init__(self, status_code=200, json_data=None, text=""):
        self.status_code, self._json, self.text = status_code, json_data, text

    def json(self):
        if self._json is None:
            raise ValueError("no json")
        return self._json


class FakeSession:
    """status=200 serves synthetic candles for whatever range is asked; other statuses return an error body."""

    def __init__(self, status=200, error=None, text=""):
        self.status, self.error, self.text, self.calls = status, error, text, []

    def post(self, url, json=None, headers=None, timeout=None):
        self.calls.append({"url": url, "body": json, "headers": headers, "timeout": timeout})
        if self.error:
            raise self.error
        if self.status != 200:
            return FakeResponse(self.status, None if self.text else {"errorCode": "DH-901", "errorMessage": "Invalid_Authentication"},
                                self.text)
        return FakeResponse(200, make_payload(date.fromisoformat(json["fromDate"]), date.fromisoformat(json["toDate"])))
