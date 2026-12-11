import hashlib
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

import notes_rag as rag

RECIPE_DIR = Path(__file__).resolve().parents[1]
NOTES_DIR = RECIPE_DIR / "sample_notes"
DIM = 4096  # wide enough that hash collisions do not blur the toy embeddings


STOPWORDS = set("a an the is are of to in and or it its how what does do why for from with by as on at be can when this that".split())


def fake_vector(text):
    """Deterministic bag-of-words vector (stopwords removed), so retrieval really works offline."""
    vector = [0.0] * DIM
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        if word in STOPWORDS:
            continue
        slot = int(hashlib.md5(word.encode()).hexdigest(), 16) % DIM
        vector[slot] = 1.0 if vector[slot] == 0 else vector[slot] + 0.2
    return vector


class FakeClient:
    def __init__(self, chat_reply="BCNF needs every determinant to be a super key [1]."):
        self.chat_reply = chat_reply
        self.embed_calls = []
        self.chat_calls = []
        self.embeddings = SimpleNamespace(create=self._embed)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._chat))

    def _embed(self, model, input):
        self.embed_calls.append({"model": model, "input": list(input)})
        # Return out of order on purpose: the code must sort by .index.
        items = [SimpleNamespace(index=i, embedding=fake_vector(t)) for i, t in enumerate(input)]
        return SimpleNamespace(data=list(reversed(items)))

    def _chat(self, **kwargs):
        self.chat_calls.append(kwargs)
        message = SimpleNamespace(content=self.chat_reply)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


@pytest.fixture
def index():
    chunks = rag.load_chunks(NOTES_DIR)
    return rag.build_index(FakeClient(), chunks, "fake-embed")


# --- chunking ------------------------------------------------------------------


def test_chunking_overlaps_and_covers_all_words():
    text = " ".join(f"w{i}" for i in range(100))
    chunks = rag.chunk_text(text, "n.md", chunk_words=40, overlap=10)
    assert [c["id"] for c in chunks] == ["n.md#1", "n.md#2", "n.md#3"]
    first, second = chunks[0]["text"].split(), chunks[1]["text"].split()
    assert first[-10:] == second[:10]
    assert chunks[-1]["text"].split()[-1] == "w99"


def test_short_text_is_one_chunk_and_empty_is_none():
    assert len(rag.chunk_text("just a few words", "n.md")) == 1
    assert rag.chunk_text("", "n.md") == []


@pytest.mark.parametrize("words,overlap", [(0, 0), (10, 10), (10, -1)])
def test_bad_chunk_settings_rejected(words, overlap):
    with pytest.raises(ValueError):
        rag.chunk_text("a b c", "n.md", words, overlap)


def test_load_chunks_reads_sample_notes():
    chunks = rag.load_chunks(NOTES_DIR)
    assert {c["source"] for c in chunks} == {"dbms_normalization.md", "os_scheduling.md", "networks_tcp_udp.md"}
    assert len({c["id"] for c in chunks}) == len(chunks)


def test_load_chunks_errors(tmp_path):
    with pytest.raises(SystemExit):
        rag.load_chunks(tmp_path / "missing")
    with pytest.raises(SystemExit):
        rag.load_chunks(tmp_path)  # exists but empty


# --- embeddings and similarity ---------------------------------------------------


def test_cosine_basics():
    assert rag.cosine([1, 0], [1, 0]) == pytest.approx(1.0)
    assert rag.cosine([1, 0], [0, 1]) == pytest.approx(0.0)
    assert rag.cosine([0, 0], [1, 1]) == 0.0
    with pytest.raises(ValueError):
        rag.cosine([1, 2], [1, 2, 3])


def test_embeddings_keep_input_order_and_batch():
    client = FakeClient()
    texts = [f"text number {i}" for i in range(5)]
    vectors = rag.embed_texts(client, texts, "fake-embed", batch_size=2)
    assert [len(call["input"]) for call in client.embed_calls] == [2, 2, 1]
    assert vectors == [fake_vector(t) for t in texts]


def test_embedding_count_mismatch_is_an_error():
    client = FakeClient()
    client.embeddings = SimpleNamespace(create=lambda model, input: SimpleNamespace(data=[]))
    with pytest.raises(ValueError):
        rag.embed_texts(client, ["a"], "m")


def test_index_reuses_cached_vectors_and_only_embeds_changes():
    client = FakeClient()
    chunks = rag.load_chunks(NOTES_DIR)
    first = rag.build_index(client, [dict(c) for c in chunks], "fake-embed")
    assert first["embedded_now"] == len(chunks)

    calls_before = len(client.embed_calls)
    again = rag.build_index(client, [dict(c) for c in chunks], "fake-embed", previous=first)
    assert again["embedded_now"] == 0
    assert len(client.embed_calls) == calls_before  # zero API calls

    edited = [dict(c) for c in chunks]
    edited[0]["text"] += " one extra sentence"
    third = rag.build_index(client, edited, "fake-embed", previous=first)
    assert third["embedded_now"] == 1

    other_model = rag.build_index(client, [dict(c) for c in chunks], "different-model", previous=first)
    assert other_model["embedded_now"] == len(chunks)


@pytest.mark.parametrize(
    "question,expected_source",
    [
        ("What is BCNF and how does it differ from 3NF?", "dbms_normalization.md"),
        ("Explain the convoy effect in FCFS scheduling", "os_scheduling.md"),
        ("How does the TCP three-way handshake work?", "networks_tcp_udp.md"),
    ],
)
def test_retrieval_finds_the_right_note(index, question, expected_source):
    hits = rag.retrieve(index, fake_vector(question), k=1, min_score=0.0)
    assert hits[0]["source"] == expected_source


# --- grounded answers ---------------------------------------------------------------


def test_answer_has_valid_citation_pointing_at_the_note(index):
    client = FakeClient("BCNF requires every determinant to be a super key [1].")
    result = rag.answer_question(client, index, "What is BCNF?", min_score=0.05)
    assert result["grounded"] is True
    assert result["citations"][0]["source"] == "dbms_normalization.md"
    assert result["citations"][0]["n"] == 1
    # The model was shown numbered sources and bounded output.
    request = client.chat_calls[0]
    assert "[1] (dbms_normalization.md)" in request["messages"][1]["content"]
    assert request["max_tokens"] == rag.MAX_ANSWER_TOKENS and request["temperature"] == 0
    # The question was embedded with the index's own model.
    assert client.embed_calls[-1]["model"] == "fake-embed"


def test_invalid_citation_numbers_are_dropped(index):
    client = FakeClient("BCNF is strict [1]. Also a made-up claim [9].")
    result = rag.answer_question(client, index, "What is BCNF?", min_score=0.05)
    assert [c["n"] for c in result["citations"]] == [1]
    assert "[9]" not in result["answer"]


def test_answer_without_valid_citation_is_not_grounded(index):
    client = FakeClient("BCNF is something to do with databases.")
    result = rag.answer_question(client, index, "What is BCNF?", min_score=0.05)
    assert result == {"question": "What is BCNF?", "answer": rag.NOT_FOUND, "grounded": False, "citations": []}


def test_off_topic_question_skips_the_chat_model(index):
    client = FakeClient()
    result = rag.answer_question(client, index, "Who won the cricket world cup in 2011?", min_score=0.6)
    assert result["answer"] == rag.NOT_FOUND and not result["grounded"]
    assert client.chat_calls == []


def test_empty_question_rejected(index):
    with pytest.raises(ValueError):
        rag.answer_question(FakeClient(), index, "   ")


def test_long_question_is_truncated(index):
    client = FakeClient()
    rag.answer_question(client, index, "bcnf " * 1000, min_score=0.0)
    assert len(client.embed_calls[-1]["input"][0]) <= rag.MAX_QUESTION_CHARS


# --- CLI ---------------------------------------------------------------------------


def test_cli_index_then_ask_end_to_end(monkeypatch, tmp_path, capsys):
    client = FakeClient("A convoy forms when a long job blocks short ones [1].")
    monkeypatch.setenv("AICREDITS_API_KEY", "sk-test-placeholder")
    monkeypatch.setattr(rag, "load_dotenv", lambda: None)
    monkeypatch.setattr(rag, "make_client", lambda key: client)
    index_path = tmp_path / "idx.json"

    monkeypatch.setattr("sys.argv", ["notes_rag.py", "index", "--notes", str(NOTES_DIR), "--index", str(index_path)])
    assert rag.main() == 0
    assert "newly embedded" in capsys.readouterr().out

    monkeypatch.setattr(
        "sys.argv",
        ["notes_rag.py", "ask", "What is the convoy effect in FCFS?", "--index", str(index_path), "--min-score", "0.05"],
    )
    assert rag.main() == 0
    output = json.loads(capsys.readouterr().out)
    assert output["grounded"] and output["citations"][0]["source"] == "os_scheduling.md"


def test_cli_ask_without_index_fails_cleanly(monkeypatch, tmp_path):
    monkeypatch.setenv("AICREDITS_API_KEY", "sk-test-placeholder")
    monkeypatch.setattr(rag, "load_dotenv", lambda: None)
    monkeypatch.setattr(rag, "make_client", lambda key: FakeClient())
    monkeypatch.setattr("sys.argv", ["notes_rag.py", "ask", "hello?", "--index", str(tmp_path / "none.json")])
    with pytest.raises(SystemExit):
        rag.main()


def test_main_without_key_exits_2(monkeypatch, capsys):
    monkeypatch.delenv("AICREDITS_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(rag, "load_dotenv", lambda: None)
    monkeypatch.setattr("sys.argv", ["notes_rag.py", "ask", "anything"])
    assert rag.main() == 2
    assert "Missing AICREDITS_API_KEY" in capsys.readouterr().err


def test_client_points_at_aicredits_and_key_fallback(monkeypatch):
    assert str(rag.make_client("sk-test-placeholder").base_url).startswith("https://api.aicredits.in/v1")
    monkeypatch.delenv("AICREDITS_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-fallback-placeholder")
    assert rag.get_api_key() == "sk-fallback-placeholder"
