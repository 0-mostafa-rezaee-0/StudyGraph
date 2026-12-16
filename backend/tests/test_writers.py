import json

import httpx

from studygraph.config import Settings
from studygraph.schemas import StudyStep
from studygraph.writers import TemplateWriter, build_writer, parse_questions


def _step(chunks, section):
    picked = [c for c in chunks if c.section == section]
    return StudyStep(step_id=1, title=section, doc_title=picked[0].title, chunk_ids=[c.chunk_id for c in picked]), picked


def test_template_writer_blanks_the_defined_term(chunks):
    step, picked = _step(chunks, "Measures of center")
    questions = TemplateWriter().write(step, picked, 2, set())
    assert len(questions) == 2
    for q in questions:
        assert "_____" in q.prompt
        assert q.answer in q.source_sentence
        assert q.answer.lower() not in q.prompt.lower()


def test_template_writer_skips_excluded_prompts(chunks):
    step, picked = _step(chunks, "Measures of center")
    first = TemplateWriter().write(step, picked, 1, set())[0]
    again = TemplateWriter().write(step, picked, 1, {first.prompt})[0]
    assert again.prompt != first.prompt


def test_parse_questions_keeps_valid_items_only(chunks):
    step, picked = _step(chunks, "Measures of center")
    sentence = next(s for s in picked[0].text.split(". ") if "median" in s)
    raw = "Sure!\n" + json.dumps(
        [
            {"prompt": "Which statistic is the middle value of sorted data?", "answer": "median", "source_sentence": sentence},
            {"prompt": "short", "answer": "x", "source_sentence": sentence},
        ]
    )
    questions = parse_questions(raw, step, picked)
    assert [q.answer for q in questions] == ["median"]
    assert parse_questions("not json", step, picked) == []


def test_ollama_writer_calls_chat_api(chunks):
    step, picked = _step(chunks, "Measures of center")
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"message": {"content": "[]"}})

    writer = build_writer(Settings(provider="ollama"), httpx.Client(transport=httpx.MockTransport(handler)))
    assert writer.write(step, picked, 2, set(), feedback="ask about outliers") == []
    assert seen["url"].endswith("/api/chat")
    assert seen["body"]["format"] == "json"
    assert "Reviewer feedback to follow: ask about outliers" in seen["body"]["messages"][1]["content"]


def test_openai_writer_sends_bearer_token(chunks):
    step, picked = _step(chunks, "Measures of center")
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("authorization")
        seen["url"] = str(request.url)
        return httpx.Response(200, json={"choices": [{"message": {"content": "[]"}}]})

    settings = Settings(provider="openai", base_url="http://llm.local/v1", api_key="test-key")
    writer = build_writer(settings, httpx.Client(transport=httpx.MockTransport(handler)))
    writer.write(step, picked, 1, set())
    assert seen["auth"] == "Bearer test-key"
    assert seen["url"] == "http://llm.local/v1/chat/completions"
