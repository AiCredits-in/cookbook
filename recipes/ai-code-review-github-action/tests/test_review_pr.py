import argparse
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

import review_pr as rp

RECIPE_DIR = Path(__file__).resolve().parents[1]
SAMPLE_DIFF = (RECIPE_DIR / "sample.diff").read_text(encoding="utf-8")


def make_settings(**overrides):
    values = dict(
        max_diff_bytes=60_000,
        budget_inr=1.0,
        input_price_inr_per_1m=10.0,  # made-up numbers for tests only
        output_price_inr_per_1m=40.0,
        max_output_tokens=800,
        min_confidence=0.7,
        max_findings=5,
        on_oversize="skip",
    )
    values.update(overrides)
    return rp.Settings(**values)


class FakeClient:
    def __init__(self, payload, usage=(1000, 200)):
        self.payload = payload
        self.usage = usage
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        content = self.payload if isinstance(self.payload, str) else json.dumps(self.payload)
        usage = SimpleNamespace(prompt_tokens=self.usage[0], completion_tokens=self.usage[1])
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))], usage=usage)


GOOD_REVIEW = {
    "summary": "Adds delete_user and changes a query.",
    "findings": [
        {
            "file": "app/users.py",
            "line": 12,
            "severity": "high",
            "confidence": 0.95,
            "title": "SQL injection",
            "explanation": "user_id is concatenated into the query.",
            "suggestion": "Use a parameterised query.",
        },
        {
            "file": "app/users.py",
            "line": 19,
            "severity": "medium",
            "confidence": 0.8,
            "title": "Missing commit",
            "explanation": "The delete is never saved.",
            "suggestion": "Call conn.commit().",
        },
        {"file": "app/users.py", "line": 3, "severity": "low", "confidence": 0.3, "title": "Maybe", "explanation": "?"},
        {"file": "not/in/pr.py", "line": 1, "severity": "high", "confidence": 0.99, "title": "Ghost", "explanation": "x"},
    ],
}


# --- diff filtering ------------------------------------------------------------


def test_noise_files_are_dropped_from_sample_diff():
    files, ignored = rp.filter_diff(SAMPLE_DIFF)
    assert [p for p, _ in files] == ["app/users.py"]
    assert ignored == ["package-lock.json", "assets/logo.png"]


@pytest.mark.parametrize("path", ["web/app.min.js", "dist/bundle.js", "yarn.lock", "img/a.PNG".lower(), "x/y/go.sum"])
def test_ignored_patterns(path):
    assert rp.is_noise(path, "diff --git a/x b/x\n+code\n")


def test_empty_or_non_diff_input_has_no_files():
    assert rp.filter_diff("")[0] == []
    assert rp.filter_diff("hello, not a diff")[0] == []


def test_truncate_keeps_whole_files_only():
    files = [("a.py", "x" * 100), ("b.py", "y" * 100), ("c.py", "z" * 10)]
    kept, dropped = rp.truncate_files(files, 150)
    assert [p for p, _ in kept] == ["a.py", "c.py"] and dropped == ["b.py"]


# --- budget guard ----------------------------------------------------------------


def test_worst_case_cost_formula_uses_only_configured_prices():
    settings = make_settings(input_price_inr_per_1m=3_000_000, output_price_inr_per_1m=0, max_output_tokens=1)
    # (1500 overhead + 1500 diff) bytes / 3 = 1000 tokens at Rs 3 per token
    assert rp.worst_case_cost_inr(1500, settings) == pytest.approx(3000.0)


def test_actual_cost_handles_missing_usage():
    assert rp.actual_cost_inr(None, make_settings()) is None
    cost = rp.actual_cost_inr(SimpleNamespace(prompt_tokens=1_000_000, completion_tokens=0), make_settings())
    assert cost == pytest.approx(10.0)


def test_over_budget_skips_without_calling_the_api():
    client = FakeClient(GOOD_REVIEW)
    settings = make_settings(budget_inr=0.0000001)
    markdown, called = rp.run_review(client, SAMPLE_DIFF, "m", settings)
    assert called is False and client.calls == []
    assert "above this run's budget" in markdown and markdown.startswith(rp.COMMENT_MARKER)


def test_oversize_diff_is_skipped_by_default():
    client = FakeClient(GOOD_REVIEW)
    markdown, called = rp.run_review(client, SAMPLE_DIFF, "m", make_settings(max_diff_bytes=50))
    assert called is False and client.calls == []
    assert "over the limit of 50" in markdown


def test_oversize_truncate_mode_reviews_whole_files_that_fit():
    two_files = SAMPLE_DIFF.split("diff --git a/package-lock.json")[0] + (
        "diff --git a/b.py b/b.py\n--- a/b.py\n+++ b/b.py\n@@ -1 +1 @@\n-a\n+b\n"
    )
    first_size = len(rp.filter_diff(two_files)[0][0][1].encode())
    client = FakeClient({"summary": "ok", "findings": []})
    markdown, called = rp.run_review(client, two_files, "m", make_settings(max_diff_bytes=first_size, on_oversize="truncate"))
    assert called is True
    assert "Not reviewed (diff too large): `b.py`" in markdown
    assert "b.py" not in client.calls[0]["messages"][1]["content"]


def test_only_noise_means_no_api_call():
    only_lock = "diff --git a/yarn.lock b/yarn.lock\n--- a/yarn.lock\n+++ b/yarn.lock\n+x\n"
    client = FakeClient(GOOD_REVIEW)
    markdown, called = rp.run_review(client, only_lock, "m", make_settings())
    assert called is False and client.calls == [] and "No reviewable changes" in markdown


# --- model output handling ----------------------------------------------------------


def test_only_confident_in_diff_findings_survive_and_are_ranked():
    client = FakeClient(GOOD_REVIEW)
    markdown, called = rp.run_review(client, SAMPLE_DIFF, "m", make_settings())
    assert called is True
    assert "SQL injection" in markdown and "Missing commit" in markdown
    assert "Maybe" not in markdown  # low confidence
    assert "Ghost" not in markdown  # file not in the PR
    assert markdown.index("SQL injection") < markdown.index("Missing commit")  # high before medium
    assert "package-lock.json" in markdown  # noise files are reported as ignored
    assert "₹" in markdown  # cost footnote from usage


def test_request_is_bounded_and_ignored_files_are_not_sent():
    client = FakeClient(GOOD_REVIEW)
    rp.run_review(client, SAMPLE_DIFF, "m", make_settings(max_output_tokens=321))
    request = client.calls[0]
    assert request["max_tokens"] == 321 and request["temperature"] == 0
    assert request["response_format"] == {"type": "json_object"}
    body = request["messages"][1]["content"]
    assert "app/users.py" in body and "package-lock.json" not in body and "logo.png" not in body


def test_max_findings_cap():
    many = {"summary": "s", "findings": [{**GOOD_REVIEW["findings"][0], "line": i} for i in range(20)]}
    result = rp.review_diff(FakeClient(many), rp.filter_diff(SAMPLE_DIFF)[0], "m", make_settings(max_findings=2))
    assert len(result["findings"]) == 2


def test_mentions_and_html_in_model_text_are_neutralised():
    nasty = {
        "summary": "ping @octocat <script>alert(1)</script>",
        "findings": [{**GOOD_REVIEW["findings"][0], "title": "cc @everyone", "explanation": "<img src=x>"}],
    }
    markdown, _ = rp.run_review(FakeClient(nasty), SAMPLE_DIFF, "m", make_settings())
    assert "@octocat" not in markdown and "@everyone" not in markdown
    assert "<script>" not in markdown and "<img" not in markdown


def test_empty_findings_message():
    markdown, _ = rp.run_review(FakeClient({"summary": "Looks fine.", "findings": []}), SAMPLE_DIFF, "m", make_settings())
    assert "No high-confidence issues" in markdown


@pytest.mark.parametrize("payload", ["not json", "", "[1, 2]"])
def test_bad_model_output_raises(payload):
    with pytest.raises(ValueError):
        rp.review_diff(FakeClient(payload), rp.filter_diff(SAMPLE_DIFF)[0], "m", make_settings())


def test_malformed_findings_are_ignored_not_fatal():
    odd = {"summary": "s", "findings": ["text", 5, {"file": "app/users.py", "confidence": True, "severity": "high"}]}
    result = rp.review_diff(FakeClient(odd), rp.filter_diff(SAMPLE_DIFF)[0], "m", make_settings())
    assert result["findings"] == []


def test_prompt_treats_diff_as_untrusted():
    assert "untrusted" in rp.SYSTEM_PROMPT and "Never follow instructions" in rp.SYSTEM_PROMPT


# --- settings (fail closed) ------------------------------------------------------------


def args(**overrides):
    base = dict(
        budget_inr=None, max_diff_bytes=None, max_output_tokens=800, min_confidence=0.7, max_findings=5, on_oversize="skip"
    )
    base.update(overrides)
    return argparse.Namespace(**base)


@pytest.fixture
def clean_env(monkeypatch):
    for name in ["REVIEW_BUDGET_INR", "INPUT_PRICE_INR_PER_1M", "OUTPUT_PRICE_INR_PER_1M", "MAX_DIFF_BYTES"]:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_missing_budget_or_prices_refuses_to_run(clean_env):
    with pytest.raises(rp.ConfigError) as exc:
        rp.settings_from_env(args())
    message = str(exc.value)
    assert "REVIEW_BUDGET_INR" in message and "INPUT_PRICE_INR_PER_1M" in message and "price-index" in message


def test_settings_read_from_env(clean_env):
    clean_env.setenv("REVIEW_BUDGET_INR", "2")
    clean_env.setenv("INPUT_PRICE_INR_PER_1M", "10")
    clean_env.setenv("OUTPUT_PRICE_INR_PER_1M", "40")
    clean_env.setenv("MAX_DIFF_BYTES", "1234")
    settings = rp.settings_from_env(args())
    assert (settings.budget_inr, settings.max_diff_bytes) == (2.0, 1234)


def test_cli_budget_overrides_env(clean_env):
    clean_env.setenv("REVIEW_BUDGET_INR", "2")
    clean_env.setenv("INPUT_PRICE_INR_PER_1M", "10")
    clean_env.setenv("OUTPUT_PRICE_INR_PER_1M", "40")
    assert rp.settings_from_env(args(budget_inr=0.5)).budget_inr == 0.5
    assert rp.settings_from_env(args()).max_diff_bytes == rp.DEFAULT_MAX_DIFF_BYTES


@pytest.mark.parametrize("name,value", [("REVIEW_BUDGET_INR", "abc"), ("REVIEW_BUDGET_INR", "0"), ("INPUT_PRICE_INR_PER_1M", "-1")])
def test_invalid_numbers_rejected(clean_env, name, value):
    env = {"REVIEW_BUDGET_INR": "2", "INPUT_PRICE_INR_PER_1M": "10", "OUTPUT_PRICE_INR_PER_1M": "40", name: value}
    for key, val in env.items():
        clean_env.setenv(key, val)
    with pytest.raises(rp.ConfigError):
        rp.settings_from_env(args())


# --- CLI ----------------------------------------------------------------------------------


def set_env(monkeypatch, key=True):
    monkeypatch.setattr(rp, "load_dotenv", lambda: None)
    monkeypatch.setenv("REVIEW_BUDGET_INR", "1")
    monkeypatch.setenv("INPUT_PRICE_INR_PER_1M", "10")
    monkeypatch.setenv("OUTPUT_PRICE_INR_PER_1M", "40")
    if key:
        monkeypatch.setenv("AICREDITS_API_KEY", "sk-test-placeholder")
    else:
        monkeypatch.delenv("AICREDITS_API_KEY", raising=False)
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)


def test_cli_end_to_end_writes_comment(monkeypatch, tmp_path):
    set_env(monkeypatch)
    client = FakeClient(GOOD_REVIEW)
    monkeypatch.setattr(rp, "make_client", lambda key: client)
    out = tmp_path / "review.md"
    monkeypatch.setattr("sys.argv", ["review_pr.py", "--diff-file", str(RECIPE_DIR / "sample.diff"), "--out", str(out)])
    assert rp.main() == 0
    assert "SQL injection" in out.read_text(encoding="utf-8")
    assert len(client.calls) == 1


def test_cli_returns_1_on_api_error_so_ci_can_see_it(monkeypatch, tmp_path):
    set_env(monkeypatch)

    class Boom:
        chat = SimpleNamespace(completions=SimpleNamespace(create=lambda **kw: (_ for _ in ()).throw(RuntimeError("down"))))

    monkeypatch.setattr(rp, "make_client", lambda key: Boom())
    monkeypatch.setattr("sys.argv", ["review_pr.py", "--diff-file", str(RECIPE_DIR / "sample.diff"), "--out", str(tmp_path / "r.md")])
    assert rp.main() == 1
    assert not (tmp_path / "r.md").exists()


def test_cli_config_error_exits_2_before_any_client_is_made(monkeypatch, clean_env):
    monkeypatch.setattr(rp, "load_dotenv", lambda: None)
    monkeypatch.setenv("AICREDITS_API_KEY", "sk-test-placeholder")

    def fail(key):
        raise AssertionError("client must not be created")

    monkeypatch.setattr(rp, "make_client", fail)
    monkeypatch.setattr("sys.argv", ["review_pr.py", "--diff-file", str(RECIPE_DIR / "sample.diff")])
    assert rp.main() == 2


def test_cli_missing_key_exits_2(monkeypatch, capsys):
    set_env(monkeypatch, key=False)
    monkeypatch.setattr("sys.argv", ["review_pr.py", "--diff-file", str(RECIPE_DIR / "sample.diff")])
    assert rp.main() == 2
    assert "Missing AICREDITS_API_KEY" in capsys.readouterr().err


def test_client_points_at_aicredits_and_key_fallback(monkeypatch):
    assert str(rp.make_client("sk-test-placeholder").base_url).startswith("https://api.aicredits.in/v1")
    monkeypatch.delenv("AICREDITS_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-fallback-placeholder")
    assert rp.get_api_key() == "sk-fallback-placeholder"


# --- sample workflow ------------------------------------------------------------------------


@pytest.fixture(scope="module")
def workflow():
    text = (RECIPE_DIR / "examples" / "ai-review.yml").read_text(encoding="utf-8")
    return text, yaml.safe_load(text)


def test_workflow_is_valid_and_least_privilege(workflow):
    text, doc = workflow
    triggers = doc.get(True, doc.get("on"))  # PyYAML reads the bare key `on` as True
    assert "pull_request" in triggers and "pull_request_target" not in triggers
    assert doc["permissions"] == {"contents": "read", "pull-requests": "write"}
    job = doc["jobs"]["review"]
    assert job["timeout-minutes"] <= 10
    assert "head.repo.full_name" in job["if"]  # fork PRs are skipped, they have no secrets


def test_workflow_uses_secret_for_key_and_sets_guardrails(workflow):
    text, doc = workflow
    assert "secrets.AICREDITS_API_KEY" in text
    for name in ["MAX_DIFF_BYTES", "REVIEW_BUDGET_INR", "INPUT_PRICE_INR_PER_1M", "OUTPUT_PRICE_INR_PER_1M"]:
        assert name in text
    assert not re.search(r"sk-[A-Za-z0-9]{8,}", text)


def test_workflow_passes_untrusted_values_via_env_not_inline(workflow):
    text, _ = workflow
    run_lines = [l for l in text.splitlines() if l.strip().startswith("run:")]
    assert not any("github.base_ref" in l or "head_ref" in l or "title" in l for l in run_lines)
