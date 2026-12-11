import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import kirana_bot as bot

RECIPE_DIR = Path(__file__).resolve().parents[1]


def tool_call(call_id, name, args):
    return SimpleNamespace(id=call_id, function=SimpleNamespace(name=name, arguments=json.dumps(args)))


def reply(content=None, tool_calls=None, tokens=50):
    message = SimpleNamespace(content=content, tool_calls=tool_calls)
    return SimpleNamespace(
        choices=[SimpleNamespace(message=message)],
        usage=SimpleNamespace(total_tokens=tokens),
    )


class FakeClient:
    """Stands in for OpenAI(): returns scripted responses and records every request."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if not self.responses:
            raise AssertionError("Unexpected extra API call")
        return self.responses.pop(0)


@pytest.fixture
def catalog():
    return bot.load_catalog(RECIPE_DIR / "catalog.json")


@pytest.fixture
def session():
    return bot.Session(customer_id="cust-test")


def test_catalog_search_finds_items(catalog):
    names = [m["name"] for m in bot.search_catalog(catalog, "basmati rice")]
    assert "Basmati Rice" in names
    assert bot.search_catalog(catalog, "!!") == []
    assert bot.search_catalog(catalog, "laptop") == []


def test_add_remove_and_totals_are_computed_in_code(catalog, session):
    bot.execute_tool(session, catalog, "add_to_cart", json.dumps({"sku": "rice_basmati_1kg", "quantity": 2}))
    bot.execute_tool(session, catalog, "add_to_cart", json.dumps({"sku": "sugar_1kg", "quantity": 1}))
    summary = bot.execute_tool(session, catalog, "view_cart", "{}")
    assert summary["total_inr"] == 2 * 120 + 48
    assert summary["status"] == "draft"

    bot.execute_tool(session, catalog, "remove_from_cart", json.dumps({"sku": "rice_basmati_1kg", "quantity": 1}))
    assert session.cart == {"rice_basmati_1kg": 1, "sugar_1kg": 1}
    bot.execute_tool(session, catalog, "remove_from_cart", json.dumps({"sku": "sugar_1kg"}))
    assert session.cart == {"rice_basmati_1kg": 1}


@pytest.mark.parametrize(
    "name,args",
    [
        ("add_to_cart", {"sku": "made_up", "quantity": 1}),
        ("add_to_cart", {"sku": "sugar_1kg", "quantity": 0}),
        ("add_to_cart", {"sku": "sugar_1kg", "quantity": -3}),
        ("add_to_cart", {"sku": "sugar_1kg", "quantity": "2"}),
        ("add_to_cart", {"sku": "sugar_1kg", "quantity": True}),
        ("add_to_cart", {"sku": "sugar_1kg", "quantity": 999}),
        ("remove_from_cart", {"sku": "sugar_1kg"}),
        ("nonexistent_tool", {}),
    ],
)
def test_bad_tool_calls_return_errors_and_leave_cart_alone(catalog, session, name, args):
    result = bot.execute_tool(session, catalog, name, json.dumps(args))
    assert "error" in result
    assert session.cart == {}


def test_malformed_tool_arguments_do_not_crash(catalog, session):
    assert "error" in bot.execute_tool(session, catalog, "add_to_cart", "{not json")
    assert "error" in bot.execute_tool(session, catalog, "add_to_cart", "[1, 2]")


def test_confirm_requires_items(catalog, session):
    assert "error" in bot.execute_tool(session, catalog, "confirm_order", "{}")
    assert not session.confirmed


def test_full_conversation_with_tool_calls(catalog, session):
    client = FakeClient(
        [
            reply(tool_calls=[tool_call("c1", "search_catalog", {"query": "rice"})]),
            reply(tool_calls=[tool_call("c2", "add_to_cart", {"sku": "rice_basmati_1kg", "quantity": 2})]),
            reply(content="Added 2 x Basmati Rice. Anything else?"),
        ]
    )
    text = bot.handle_message(client, session, catalog, "2 kg basmati rice chahiye")
    assert text == "Added 2 x Basmati Rice. Anything else?"
    assert session.cart == {"rice_basmati_1kg": 2}
    assert session.turns == 1
    assert session.tokens_used == 150
    # The tool result was fed back to the model with the matching call id.
    last_request = client.calls[-1]["messages"]
    assert [m["role"] for m in last_request][-2:] == ["assistant", "tool"]
    assert last_request[-1]["tool_call_id"] == "c2"
    # Cost controls are sent on every request.
    assert all(call["max_tokens"] == bot.MAX_OUTPUT_TOKENS for call in client.calls)


def test_confirm_flow_builds_structured_summary(catalog, session):
    client = FakeClient(
        [
            reply(tool_calls=[tool_call("c1", "add_to_cart", {"sku": "tea_250g", "quantity": 1})]),
            reply(content="Added tea. Shall I confirm?"),
            reply(tool_calls=[tool_call("c2", "confirm_order", {"delivery_note": "Ring the bell"})]),
            reply(content="Order confirmed!"),
        ]
    )
    bot.handle_message(client, session, catalog, "1 tea")
    bot.handle_message(client, session, catalog, "yes confirm")
    summary = bot.build_order_summary(session, catalog)
    assert summary == {
        "customer_id": "cust-test",
        "status": "confirmed",
        "items": [
            {
                "sku": "tea_250g",
                "name": "Tea Powder",
                "unit": "250 g pack",
                "quantity": 1,
                "unit_price_inr": 110.0,
                "line_total_inr": 110.0,
            }
        ],
        "total_inr": 110.0,
        "delivery_note": "Ring the bell",
    }
    # After confirmation no further model calls are made.
    calls_before = len(client.calls)
    assert "already confirmed" in bot.handle_message(client, session, catalog, "one more thing")
    assert len(client.calls) == calls_before


def test_turn_limit_stops_api_calls(catalog, session):
    client = FakeClient([reply(content="hello")] * 5)
    for _ in range(2):
        bot.handle_message(client, session, catalog, "hi", max_turns=2)
    blocked = bot.handle_message(client, session, catalog, "hi again", max_turns=2)
    assert "chat limit" in blocked
    assert len(client.calls) == 2


def test_token_limit_stops_api_calls(catalog, session):
    client = FakeClient([reply(content="hello", tokens=900)])
    bot.handle_message(client, session, catalog, "hi", max_session_tokens=500)
    assert session.tokens_used == 900
    assert "chat limit" in bot.handle_message(client, session, catalog, "hi", max_session_tokens=500)
    assert len(client.calls) == 1


def test_tool_loop_is_bounded(catalog, session):
    looping = [reply(tool_calls=[tool_call(f"c{i}", "view_cart", {})]) for i in range(10)]
    client = FakeClient(looping)
    text = bot.handle_message(client, session, catalog, "loop forever")
    assert len(client.calls) == bot.MAX_TOOL_ROUNDS
    assert "could not finish" in text


def test_long_messages_are_cut_before_sending(catalog, session):
    client = FakeClient([reply(content="ok")])
    bot.handle_message(client, session, catalog, "x" * 5000)
    sent_user = [m for m in client.calls[0]["messages"] if m["role"] == "user"][0]
    assert len(sent_user["content"]) == bot.MAX_USER_CHARS


def test_customers_have_separate_sessions(catalog):
    client = FakeClient(
        [
            reply(tool_calls=[tool_call("a", "add_to_cart", {"sku": "sugar_1kg", "quantity": 1})]),
            reply(content="done a"),
            reply(content="done b"),
        ]
    )
    sessions = bot.run_script(
        client, catalog, [("cust-a", "1 sugar"), ("cust-b", "hello")], bot.DEFAULT_MODEL, 30, 20_000
    )
    assert sessions["cust-a"].cart == {"sugar_1kg": 1}
    assert sessions["cust-b"].cart == {}


def test_trim_history_never_starts_with_a_tool_message():
    history = [{"role": "user", "content": "u0"}]
    for i in range(30):
        history += [
            {"role": "assistant", "content": None, "tool_calls": []},
            {"role": "tool", "tool_call_id": str(i), "content": "{}"},
        ]
    history.append({"role": "user", "content": "latest"})
    trimmed = bot.trim_history(history, limit=10)
    assert trimmed[0]["role"] == "user"
    assert trimmed[-1]["content"] == "latest"


def test_parse_script_skips_comments_and_validates(tmp_path):
    good = tmp_path / "chat.txt"
    good.write_text("# comment\n\ncust-a: hello there\n", encoding="utf-8")
    assert bot.parse_script(good) == [("cust-a", "hello there")]
    bad = tmp_path / "bad.txt"
    bad.write_text("no separator here\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        bot.parse_script(bad)


def test_sample_script_matches_sample_catalog():
    rows = bot.parse_script(RECIPE_DIR / "sample_conversation.txt")
    assert {customer for customer, _ in rows} == {"cust-a", "cust-b"}


def test_api_key_fallback(monkeypatch):
    monkeypatch.delenv("AICREDITS_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert bot.get_api_key() is None
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-placeholder")
    assert bot.get_api_key() == "sk-test-placeholder"
    monkeypatch.setenv("AICREDITS_API_KEY", "sk-primary-placeholder")
    assert bot.get_api_key() == "sk-primary-placeholder"


def test_client_points_at_aicredits():
    client = bot.make_client("sk-test-placeholder")
    assert str(client.base_url).startswith("https://api.aicredits.in/v1")


def test_main_without_key_exits_2_and_makes_no_request(monkeypatch, capsys):
    monkeypatch.delenv("AICREDITS_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(bot, "load_dotenv", lambda: None)
    monkeypatch.setattr("sys.argv", ["kirana_bot.py"])
    assert bot.main() == 2
    assert "Missing AICREDITS_API_KEY" in capsys.readouterr().err
