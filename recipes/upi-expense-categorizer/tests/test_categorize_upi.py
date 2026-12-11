import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import categorize_upi as cu

RECIPE_DIR = Path(__file__).resolve().parents[1]


def completion(payload):
    content = payload if isinstance(payload, str) else json.dumps(payload)
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


class FakeClient:
    def __init__(self, responder):
        self.responder = responder
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        return completion(self.responder(kwargs))


def ids_in_request(kwargs):
    text = kwargs["messages"][-1]["content"]
    payload = json.loads(text.split("Messages:\n", 1)[1])
    return [item["id"] for item in payload]


def answer_all(category="shopping", confidence=0.9):
    def responder(kwargs):
        return {
            "results": [
                {"id": i, "category": category, "merchant": f"merchant {i}", "confidence": confidence}
                for i in ids_in_request(kwargs)
            ]
        }

    return responder


# --- local parsing -----------------------------------------------------------


def test_parses_amount_date_direction_and_vpa():
    row = cu.parse_sms("Rs.349.00 debited from A/c XX1234 on 02-12-25 to VPA swiggy@upi (UPI Ref 500011112222).", 1)
    assert row["amount_inr"] == 349.0
    assert row["date"] == "2025-12-02"
    assert row["direction"] == "debit"
    assert row["merchant_hint"] == "swiggy@upi"


def test_indian_number_format_and_balance_is_ignored():
    row = cu.parse_sms("A/c XX1234 debited Rs.2,499.00 on 05-12-25 at AMAZON PAY INDIA. Avl Bal Rs.12,500.00", 1)
    assert row["amount_inr"] == 2499.0
    assert "12,500" not in row["text"]
    assert "AMAZON PAY INDIA" in row["merchant_hint"]


def test_credit_direction():
    row = cu.parse_sms("Rs.42,000.00 credited to A/c XX1234 on 01-12-25 by NEFT from DEMO TECH PVT LTD.", 1)
    assert row["direction"] == "credit"
    assert row["amount_inr"] == 42000.0


@pytest.mark.parametrize(
    "line",
    [
        "Your OTP for login is 482913. Do not share it with anyone.",
        "Hello, your statement is ready.",
        "Rs.100 offer just for you! Click now",
    ],
)
def test_non_transactions_are_skipped(line):
    assert cu.parse_sms(line, 1) is None


def test_redact_removes_identifying_digits():
    cleaned = cu.redact("Paid by 9876543210 from A/c No. XX123456 Ref 500011112222 Avl Bal Rs.5,000.00")
    assert "9876543210" not in cleaned
    assert "500011112222" not in cleaned
    assert "123456" not in cleaned
    assert "5,000" not in cleaned


def test_bad_dates_are_dropped():
    assert cu.parse_date("on 45-13-25") is None
    assert cu.parse_date("on 03/12/2025") == "2025-12-03"


# --- categorisation ----------------------------------------------------------


def parsed_sample(max_rows=200):
    return cu.parse_lines(cu.read_lines(RECIPE_DIR / "sample_sms.txt"), max_rows)


def test_rules_and_credits_never_reach_the_model():
    rows, skipped = parsed_sample()
    client = FakeClient(answer_all("other", 0.9))
    meta = cu.categorize_rows(client, rows, "test-model")
    sent_ids = {i for call in client.calls for i in ids_in_request(call)}
    by_id = {r["id"]: r for r in rows}
    for row_id in sent_ids:
        assert by_id[row_id]["source"] == "model"
        assert by_id[row_id]["direction"] == "debit"
    assert meta["llm_calls"] == 1
    assert skipped == 1  # the OTP line
    assert {r["category"] for r in rows if r["direction"] == "credit"} == {"income"}
    assert by_id[1]["category"] == "food" and by_id[1]["source"] == "rule"


def test_full_report_has_clean_categories_and_totals():
    rows, skipped = parsed_sample()
    meta = cu.categorize_rows(FakeClient(answer_all("shopping", 0.8)), rows, "test-model")
    report = cu.build_report(rows, meta, skipped)
    assert all(t["category"] in cu.CATEGORIES + ["income"] for t in report["transactions"])
    assert all("merchant_hint" not in t for t in report["transactions"])
    totals = report["totals_by_category_inr"]
    assert "income" not in totals  # credits are not spending
    assert totals["rent"] == 18000.0
    assert totals["food"] == 349.0 + 220.0 + 310.0
    assert report["summary"]["errors"] == []
    json.dumps(report)  # must be serialisable


def test_invalid_model_category_becomes_other_and_flagged():
    rows, _ = parsed_sample()
    meta = cu.categorize_rows(FakeClient(answer_all("crypto-gambling", 0.99)), rows, "m")
    model_rows = [r for r in rows if r["source"] == "model"]
    assert model_rows and all(r["category"] == "other" and r["needs_review"] for r in model_rows)
    assert meta["errors"] == []


def test_low_confidence_is_flagged_for_review():
    rows, _ = parsed_sample()
    cu.categorize_rows(FakeClient(answer_all("food", 0.2)), rows, "m")
    assert all(r["needs_review"] for r in rows if r["source"] == "model")


def test_malformed_json_falls_back_without_crashing():
    rows, skipped = parsed_sample()
    meta = cu.categorize_rows(FakeClient(lambda kw: "this is not json"), rows, "m")
    report = cu.build_report(rows, meta, skipped)
    assert report["summary"]["errors"]
    fallback = [r for r in rows if r["source"] == "fallback"]
    assert fallback and all(r["category"] == "other" and r["needs_review"] for r in fallback)


def test_model_skipping_or_inventing_ids_is_handled():
    def responder(kwargs):
        ids = ids_in_request(kwargs)
        return {"results": [{"id": 9999, "category": "food"}, {"id": ids[0], "category": "travel", "confidence": 0.9}]}

    rows, _ = parsed_sample()
    cu.categorize_rows(FakeClient(responder), rows, "m")
    model_rows = [r for r in rows if r["source"] == "model"]
    fallback_rows = [r for r in rows if r["source"] == "fallback"]
    assert len(model_rows) == 1 and model_rows[0]["category"] == "travel"
    assert fallback_rows and all(r["needs_review"] for r in fallback_rows)


def test_batching_splits_requests():
    rows, _ = parsed_sample()
    client = FakeClient(answer_all())
    meta = cu.categorize_rows(client, rows, "m", batch_size=1)
    pending = sum(1 for r in rows if r["source"] == "model")
    assert meta["llm_calls"] == pending == len(client.calls) and pending > 1
    assert all(len(ids_in_request(c)) == 1 for c in client.calls)


def test_no_rules_sends_every_debit():
    rows, _ = parsed_sample()
    client = FakeClient(answer_all())
    cu.categorize_rows(client, rows, "m", use_rules=False)
    sent = {i for call in client.calls for i in ids_in_request(call)}
    assert sent == {r["id"] for r in rows if r["direction"] == "debit"}


def test_request_uses_json_mode_and_sends_no_account_digits():
    rows, _ = parsed_sample()
    client = FakeClient(answer_all())
    cu.categorize_rows(client, rows, "m")
    request = client.calls[0]
    assert request["response_format"] == {"type": "json_object"}
    assert request["temperature"] == 0
    body = json.dumps(request["messages"])
    assert "XX1234" not in body and "5000" not in body


def test_max_rows_caps_work():
    rows, skipped = parsed_sample(max_rows=3)
    assert len(rows) == 3
    assert skipped > 1


# --- CLI ----------------------------------------------------------------------


def test_dry_run_needs_no_key_and_makes_no_request(monkeypatch, capsys):
    monkeypatch.delenv("AICREDITS_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr("sys.argv", ["categorize_upi.py", "--input", str(RECIPE_DIR / "sample_sms.txt"), "--dry-run"])
    assert cu.main() == 0
    assert "Would send" in capsys.readouterr().out


def test_main_end_to_end_with_fake_client(monkeypatch, tmp_path):
    out = tmp_path / "report.json"
    monkeypatch.setenv("AICREDITS_API_KEY", "sk-test-placeholder")
    monkeypatch.setattr(cu, "load_dotenv", lambda: None)
    monkeypatch.setattr(cu, "make_client", lambda key: FakeClient(answer_all("shopping", 0.9)))
    monkeypatch.setattr(
        "sys.argv", ["categorize_upi.py", "--input", str(RECIPE_DIR / "sample_sms.txt"), "--out", str(out)]
    )
    assert cu.main() == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["summary"]["parsed"] == 14
    assert report["totals_by_category_inr"]["rent"] == 18000.0


def test_main_without_key_exits_2(monkeypatch, capsys):
    monkeypatch.delenv("AICREDITS_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(cu, "load_dotenv", lambda: None)
    monkeypatch.setattr("sys.argv", ["categorize_upi.py", "--input", str(RECIPE_DIR / "sample_sms.txt")])
    assert cu.main() == 2
    assert "Missing AICREDITS_API_KEY" in capsys.readouterr().err


def test_client_points_at_aicredits_and_key_fallback(monkeypatch):
    assert str(cu.make_client("sk-test-placeholder").base_url).startswith("https://api.aicredits.in/v1")
    monkeypatch.delenv("AICREDITS_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-fallback-placeholder")
    assert cu.get_api_key() == "sk-fallback-placeholder"
