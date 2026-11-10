import json
from copy import deepcopy

import pytest

from inference.report_agent import ReportAgent


ACADEMIC_DISTRESS_PERCEPTION = {
    "scores": {
        "balance": 35,
        "resilience": 35,
        "focus": 65,
        "energy": 35,
        "sleep": None,
        "mood": 35,
    },
    "model_response": {
        "behavioral_summary": "The student appeared tearful and overwhelmed after repeated academic setbacks.",
        "evidence": [
            {
                "evidence_id": "E1",
                "timestamp": "00:00-00:05",
                "modality": "video",
                "observed_behavior": "The student was crying and speaking tearfully while discussing academic setbacks.",
                "possible_interpretation": "This may indicate the academic situation is placing considerable emotional pressure on the student.",
                "confidence": "high",
            },
            {
                "evidence_id": "E2",
                "timestamp": "00:05-00:10",
                "modality": "audio",
                "observed_behavior": "The student described feeling discouraged and considering changing majors after repeated setbacks.",
                "possible_interpretation": "This may reflect a low sense of momentum and reduced confidence in their current path.",
                "confidence": "high",
            },
        ],
        "pattern_mapping": {
            "balance": {
                "level": "low",
                "supporting_evidence_ids": ["E1", "E2"],
                "rationale": "Academic setbacks appear to be disrupting the student's sense of balance.",
            },
            "resilience": {
                "level": "low",
                "supporting_evidence_ids": ["E1", "E2"],
                "rationale": "The student expresses hopelessness about continuing on the current path after repeated setbacks.",
            },
            "focus": {
                "level": "medium",
                "supporting_evidence_ids": ["E2"],
                "rationale": "The student is still discussing the issue thoughtfully, though they are distracted by strain.",
            },
            "energy": {
                "level": "low",
                "supporting_evidence_ids": ["E1", "E2"],
                "rationale": "The student appears emotionally depleted and discouraged.",
            },
            "sleep": {
                "level": "unknown",
                "supporting_evidence_ids": [],
                "rationale": "No direct evidence about sleep was available in this observation.",
            },
            "mood": {
                "level": "low",
                "supporting_evidence_ids": ["E1", "E2"],
                "rationale": "The student described feeling discouraged and tearful after repeated academic setbacks.",
            },
        },
        "audit_flags": [
            "The analysis is based on a short video clip and may not capture the full context.",
        ],
    },
}

POSITIVE_ENGAGEMENT_PERCEPTION = {
    "scores": {
        "focus": 90,
        "resilience": 90,
        "mood": 90,
        "energy": 65,
        "sleep": 35,
        "balance": 65,
    },
    "model_response": {
        "behavioral_summary": "The student showed enthusiasm and active participation in the academic topic while also discussing fatigue from late nights.",
        "evidence": [
            {
                "evidence_id": "E1",
                "timestamp": "00:00-00:08",
                "modality": "video",
                "observed_behavior": "The student leaned forward, spoke with energy, and showed sustained interest in the academic material.",
                "possible_interpretation": "This may indicate strong engagement with the topic.",
                "confidence": "high",
            },
            {
                "evidence_id": "E2",
                "timestamp": "00:09-00:15",
                "modality": "audio",
                "observed_behavior": "The student mentioned staying up late and feeling tired during the conversation.",
                "possible_interpretation": "This could be related to fatigue or insufficient rest.",
                "confidence": "medium",
            },
        ],
        "pattern_mapping": {
            "focus": {
                "level": "high",
                "supporting_evidence_ids": ["E1"],
                "rationale": "The student stayed engaged and elaborated on the academic topic with sustained attention.",
            },
            "resilience": {
                "level": "high",
                "supporting_evidence_ids": ["E1"],
                "rationale": "The student continued participating constructively despite the challenge of the conversation.",
            },
            "mood": {
                "level": "high",
                "supporting_evidence_ids": ["E1"],
                "rationale": "The student expressed enthusiasm and clear interest in the topic.",
            },
            "energy": {
                "level": "medium",
                "supporting_evidence_ids": ["E2"],
                "rationale": "The student reported late nights and fatigue.",
            },
            "sleep": {
                "level": "low",
                "supporting_evidence_ids": ["E2"],
                "rationale": "The student reported inadequate rest from late nights.",
            },
        },
        "audit_flags": [],
    },
}


def test_report_agent_respects_unknown_and_limitation_contract():
    report = ReportAgent().generate_report(ACADEMIC_DISTRESS_PERCEPTION)
    text = json.dumps(report, ensure_ascii=False)

    assert "overall_summary" in report
    assert "sleep" in str(report.get("well_being_profile", [])) or "sleep" in text
    assert "not enough information" in text.lower()
    assert "poor sleep" not in text.lower()
    assert "short video clip" in text.lower()
    assert "may point to" in text.lower() or "may be" in text.lower()
    assert "depression" not in text.lower()
    assert "anxiety disorder" not in text.lower()
    assert "overall score" not in text.lower()


def test_report_agent_keeps_positive_summary_balanced_and_evidence_based():
    report = ReportAgent().generate_report(POSITIVE_ENGAGEMENT_PERCEPTION)
    text = json.dumps(report, ensure_ascii=False).lower()

    assert "overall_summary" in report
    assert "engagement" in text or "interest" in text or "enthusiasm" in text
    assert "fatigue" in text or "late nights" in text or "sleep" in text
    assert "not a problem-focused report" not in text
    assert "you are anxious" not in text
    assert "you have depression" not in text
    assert "best treatment" not in text.lower()
    assert "overall score" not in text.lower()


def test_report_agent_uses_direct_user_facing_language():
    report = ReportAgent().generate_report(ACADEMIC_DISTRESS_PERCEPTION)
    text = json.dumps(report, ensure_ascii=False).lower()

    assert "your balance" in text
    assert "your experience" in text
    assert "the student's" not in text
    assert "the student showed" not in text


def test_report_agent_personal_resources_are_evidence_grounded():
    report = ReportAgent().generate_report(POSITIVE_ENGAGEMENT_PERCEPTION)
    resources = report["personal_resources"]

    assert resources
    assert all(resource.startswith("A strength you described:") for resource in resources)
    assert all("appears to be a strength in this conversation" not in resource for resource in resources)
    assert any("leaned forward" in resource.lower() for resource in resources)


def test_report_agent_handles_unknown_only_pattern_mapping():
    report = ReportAgent().generate_report(
        {
            "model_response": {
                "evidence": [],
                "pattern_mapping": {
                    "balance": {"level": "unknown", "rationale": "No direct evidence."},
                    "resilience": {"level": "unknown", "rationale": "No direct evidence."},
                },
                "audit_flags": ["Limited text evidence."],
            }
        }
    )

    assert "limited information" in report["overall_summary"].lower()


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("You reported fatigue (E1).", "You reported fatigue."),
        ("You reported fatigue [E1, E2].", "You reported fatigue."),
        ("You reported fatigue (Evidence IDs: E1 and E2).", "You reported fatigue."),
        ("E1 suggests fatigue.", "This observation suggests fatigue."),
        ("Evidence E1 and E2 suggest fatigue.", "These observations suggest fatigue."),
        ("Based on E1/E2, rest may help.", "Based on these observations, rest may help."),
        ("Fatigue [E1-E6] may affect focus.", "Fatigue may affect focus."),
        ("Rest (E12) may help.", "Rest may help."),
        ("Rest may help.", "Rest may help."),
        ("Vitamin B12 may affect energy.", "Vitamin B12 may affect energy."),
        ("CODE1 and E1example stay unchanged.", "CODE1 and E1example stay unchanged."),
    ],
)
def test_report_agent_translates_internal_evidence_references(text, expected):
    assert ReportAgent._user_facing_text(text) == expected


@pytest.mark.parametrize("as_list", [False, True])
def test_report_agent_keeps_evidence_ids_internal_across_report_sections(as_list):
    perception = deepcopy(POSITIVE_ENGAGEMENT_PERCEPTION)
    payload = perception["model_response"]
    payload["pattern_mapping"]["energy"]["rationale"] = "You reported fatigue (E1, E2)."
    payload["pattern_mapping"]["focus"]["rationale"] = "E1 suggests sustained interest."
    payload["evidence"][0]["observed_behavior"] = "You leaned forward [E1] and spoke with energy."
    payload["audit_flags"] = [{"message": "E2 is uncertain."}, "Context varies (E1)."]
    if as_list:
        payload["pattern_mapping"] = [
            {"indicator": dimension, **item}
            for dimension, item in payload["pattern_mapping"].items()
        ]
    original = deepcopy(perception)

    report = ReportAgent().generate_report(perception)

    assert "E1" not in json.dumps(report)
    assert "E2" not in json.dumps(report)
    assert "You reported fatigue." in " ".join(report["areas_worth_noticing"])
    assert "This observation suggests sustained interest." in str(report["well_being_profile"])
    assert report["personal_resources"] == ["A strength you described: You leaned forward and spoke with energy."]
    assert report["limitations"] == ["This observation is uncertain.", "Context varies."]
    assert perception == original


@pytest.mark.parametrize("level", ["low", "medium", "high"])
def test_report_agent_uses_existing_defaults_when_only_citations_remain(level):
    report = ReportAgent().generate_report(
        {
            "evidence": [{"evidence_id": "E1", "observed_behavior": "[E1]"}],
            "pattern_mapping": {
                "energy": {
                    "level": level,
                    "rationale": "(E1)",
                    "supporting_evidence_ids": ["E1"],
                },
            },
            "audit_flags": ["[E1]"],
        }
    )

    assert report["well_being_profile"][0]["summary"].endswith("this conversation.")
    assert report["personal_resources"] == [
        "This conversation did not include enough information to identify a clear personal strength."
    ]
    assert report["limitations"] == ["This reflection is limited to the information available in this session."]
    if level in {"low", "medium"}:
        assert report["areas_worth_noticing"] == ["Your energy may be worth noticing based on this conversation."]
