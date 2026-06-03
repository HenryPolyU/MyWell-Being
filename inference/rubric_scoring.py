from typing import Dict, List, Optional
import logging
import json

# configure a simple file logger for scoring traceability
logger = logging.getLogger("rubric_scoring")
if not logger.handlers:
    fh = logging.FileHandler("system.log")
    fh.setLevel(logging.INFO)
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(fh)
    logger.setLevel(logging.INFO)

BASE_SCORE = {
    "high": 90,
    "medium": 65,
    "low": 35,
    "unknown": None
}

CONFIDENCE_BONUS = {
    "high": 10,
    "medium": 5,
    "low": 0
}

def score_indicator(level: str, evidence: List[Dict], directly_observed: bool = False) -> Optional[int]:
    # detailed trace of scoring steps
    steps = []

    if level == "unknown":
        steps.append({"step": "level_unknown", "level": level, "score": None})
        logger.info(json.dumps({"action": "score_trace", "level": level, "steps": steps}))
        return None

    score = BASE_SCORE.get(level, 0) or 0
    steps.append({"step": "base_score", "level": level, "score": score})

    if evidence:
        conf_map = {"high": 3, "medium": 2, "low": 1}
        total = 0
        for ev in evidence:
            c = ev.get("confidence", "low")
            total += conf_map.get(c, 1)
            steps.append({"step": "evidence_confidence", "evidence_id": ev.get("evidence_id"), "confidence": c})
        avg_confidence = total / len(evidence)
        steps.append({"step": "avg_confidence", "avg_confidence": avg_confidence})

        if avg_confidence >= 2.5:
            score += 8
            steps.append({"step": "confidence_adjust", "change": "+8", "reason": "avg_confidence>=2.5"})
        elif avg_confidence >= 1.8:
            score += 4
            steps.append({"step": "confidence_adjust", "change": "+4", "reason": "1.8<=avg_confidence<2.5"})
        else:
            score -= 3
            steps.append({"step": "confidence_adjust", "change": "-3", "reason": "avg_confidence<1.8"})

        if len(evidence) >= 3:
            score += 5
            steps.append({"step": "evidence_count_adjust", "change": "+5", "reason": "len(evidence)>=3"})
        elif len(evidence) == 1:
            score -= 3
            steps.append({"step": "evidence_count_adjust", "change": "-3", "reason": "len(evidence)==1"})

    else:
        steps.append({"step": "no_evidence", "note": "no evidence provided"})

    if directly_observed:
        score += 6
        steps.append({"step": "directly_observed_adjust", "change": "+6"})
    else:
        score -= 4
        steps.append({"step": "not_directly_observed_adjust", "change": "-4"})

    final = max(0, min(100, round(score)))
    steps.append({"step": "final_score", "final": final})

    # write trace to system log
    try:
        logger.info(json.dumps({
            "action": "score_trace",
            "level": level,
            "evidence_ids": [e.get("evidence_id") for e in evidence] if evidence else [],
            "directly_observed": directly_observed,
            "steps": steps,
        }))
    except Exception:
        pass

    return final


def score_all_indicators(pattern_mapping: Dict[str, Dict], evidence: List[Dict]) -> Dict[str, Optional[int]]:
    results = {}
    for indicator, item in pattern_mapping.items():
        supporting_ids = set(item.get("supporting_evidence_ids", []))
        indicator_evidence = [e for e in evidence if e.get("evidence_id") in supporting_ids]

        directly_observed = len(indicator_evidence) > 0

        results[indicator] = score_indicator(
            level=item.get("level", "unknown"),
            evidence=indicator_evidence,
            directly_observed=directly_observed
        )
    return results