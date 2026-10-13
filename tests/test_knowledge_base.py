import json

from inference.conversation_agent import ConversationAgent
from inference.knowledge_base import PolyUResourceRetriever


def test_polyu_retriever_finds_support_resources_for_traditional_chinese_query():
    retriever = PolyUResourceRetriever()

    results = retriever.retrieve("港理大有沒有心理輔導服務？")

    assert results
    assert all(result["source_url"].startswith("https://") for result in results)
    assert any("輔導" in result["rag_text"] or "心理" in result["rag_text"] for result in results)


def test_polyu_retriever_returns_nothing_for_unrelated_query():
    retriever = PolyUResourceRetriever()

    assert retriever.retrieve("How do I make chocolate cake?") == []


def test_polyu_retriever_finds_official_cafes_for_coffee_query():
    retriever = PolyUResourceRetriever()

    results = retriever.retrieve("推薦喝咖啡的地方")

    assert results
    assert all(result["scope"] == "on_campus" for result in results)
    assert all("咖啡" in result["rag_text"] or "coffee" in result["rag_text"].casefold() for result in results)
    assert any(result["id"] == "dining-libcafe" for result in results)
    assert all(result["id"] != "dining-h-cafe" for result in results)


def test_conversation_agent_injects_retrieved_context_and_recent_turns():
    record = {
        "name_en": "PolyU Counselling Service",
        "rag_text": "PolyU students can book a counselling appointment.",
        "source_name": "PolyU Student Affairs Office",
        "source_url": "https://example.org/counselling",
        "verified_at": "2026-08-26",
    }

    class StubRetriever:
        query = ""
        queries = []

        def retrieve(self, query):
            self.query = query
            self.queries.append(query)
            return [record] if "PolyU" in query or "counselling" in query else []

    agent = ConversationAgent.__new__(ConversationAgent)
    agent.system_prompt = "Base prompt"
    agent.resource_retriever = StubRetriever()
    captured = {}

    def run_model(system_prompt, *_args, **_kwargs):
        captured["system_prompt"] = system_prompt
        return "answer"

    agent._run_model = run_model
    result = agent.generate_response("Where is it?", history=[("Does PolyU offer counselling?", "Yes.")])

    assert result == "answer"
    assert "Does PolyU offer counselling?" in agent.resource_retriever.query
    assert agent.resource_retriever.queries[0] == "Where is it?"
    assert record["source_url"] in captured["system_prompt"]
    assert record["verified_at"] in captured["system_prompt"]
    assert agent.get_last_citations() == [{
        "name": "PolyU Counselling Service",
        "source_name": "PolyU Student Affairs Office",
        "source_url": "https://example.org/counselling",
        "verified_at": "2026-08-26",
    }]


def test_unrelated_turn_clears_previous_citations():
    class StubRetriever:
        def retrieve(self, query):
            return [{
                "name_zh": "理大輔導服務",
                "rag_text": "PolyU counselling support.",
                "source_url": "https://example.org/counselling",
            }] if "PolyU" in query else []

    agent = ConversationAgent.__new__(ConversationAgent)
    agent.system_prompt = "Base prompt"
    agent.resource_retriever = StubRetriever()

    agent._system_prompt_for_query("Does PolyU offer counselling?")
    assert agent.get_last_citations()

    agent._system_prompt_for_query("Tell me about baking bread.")
    assert agent.get_last_citations() == []


def test_current_campus_event_search_skips_local_knowledge_and_citations():
    class StubRetriever:
        queries = []

        def retrieve(self, query):
            self.queries.append(query)
            return [{
                "name_en": "Unrelated counselling service",
                "rag_text": "Book a counselling appointment.",
                "source_name": "PolyU Student Affairs Office",
                "source_url": "https://example.org/counselling",
                "verified_at": "2026-08-26",
            }]

    agent = ConversationAgent.__new__(ConversationAgent)
    agent.system_prompt = "Base prompt"
    agent.resource_retriever = StubRetriever()

    prompt = agent._system_prompt_for_query(
        "請搜尋港理工本週有哪些校園活動，列出活動名稱、日期及官方來源連結。"
    )

    assert agent.resource_retriever.queries == []
    assert "Use the web_search tool" in prompt
    assert "Do not use or cite local knowledge-base records" in prompt
    assert "Today's date in Hong Kong is" in prompt
    assert "event dates are after today's date" in prompt
    assert "counselling" not in prompt
    assert agent.get_last_citations() == []


def test_new_cafe_topic_does_not_reuse_previous_counselling_records():
    retriever = PolyUResourceRetriever()
    agent = ConversationAgent.__new__(ConversationAgent)
    agent.system_prompt = "Base prompt"
    agent.resource_retriever = retriever

    prompt = agent._system_prompt_for_query(
        "推薦喝咖啡的地方",
        history=[("港理工有什麼心理輔導支援？", "有學生事務處輔導服務。")],
    )

    citations = agent.get_last_citations()
    assert citations
    assert all(
        citation["source_name"] == "PolyU Campus Facilities and Sustainability Office"
        for citation in citations
    )
    assert "counseling-polyu-sao" not in prompt
    assert "do not invent businesses" in prompt


def test_explicit_booking_follow_up_uses_previous_resource_question():
    agent = ConversationAgent.__new__(ConversationAgent)
    agent.system_prompt = "Base prompt"
    agent.resource_retriever = PolyUResourceRetriever()

    agent._system_prompt_for_query(
        "那要怎麼預約？",
        history=[("港理工有什麼心理輔導支援？", "有學生事務處輔導服務。")],
    )

    assert any(
        citation["source_url"].startswith("https://www.polyu.edu.hk/")
        for citation in agent.get_last_citations()
    )


def test_deep_response_keeps_json_contract_with_resource_context():
    class StubRetriever:
        def retrieve(self, _query):
            return [{
                "name_en": "PolyU Counselling Service",
                "rag_text": "Book through the Student Affairs Office.",
                "source_name": "PolyU Student Affairs Office",
                "source_url": "https://example.org/counselling",
                "verified_at": "2026-08-26",
            }]

    agent = ConversationAgent.__new__(ConversationAgent)
    agent.system_prompt = "Return JSON with phase, question_number, and response."
    agent.resource_retriever = StubRetriever()
    captured = {}
    raw = json.dumps({"phase": 1, "question_number": 1, "response": "Here is the resource."})

    def run_model(system_prompt, *_args, **_kwargs):
        captured["system_prompt"] = system_prompt
        return raw

    agent._run_model = run_model
    response, workflow_step, raw_response = agent.generate_response_with_progress(
        "Can PolyU students get counselling?"
    )

    assert response == "Here is the resource."
    assert workflow_step == {"phase": 1, "question_number": 1}
    assert raw_response == raw
    assert "Preserve the response format" in captured["system_prompt"]