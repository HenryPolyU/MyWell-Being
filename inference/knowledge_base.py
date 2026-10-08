import json
import math
import re
from pathlib import Path
from typing import Any


_HAN_RUN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]+")
_LATIN_WORD = re.compile(r"[a-z0-9]+")
_RESOURCE_INTENT_TERMS = (
    "輔導",
    "辅导",
    "counsel",
    "心理",
    "精神健康",
    "身心",
    "咖啡",
    "咖啡廳",
    "咖啡厅",
    "餐廳",
    "餐厅",
    "飯堂",
    "饭堂",
    "餐飲",
    "餐饮",
    "mental",
    "wellness",
    "clinic",
    "coffee",
    "cafe",
    "café",
    "restaurant",
    "canteen",
    "dining",
    "food",
    "診所",
    "诊所",
    "理大",
    "港理工",
    "polyu",
    "polytechnic",
    "student affairs",
)
_QUERY_ALIASES = (
    ("counseling", "counselling", "counsel", "輔導", "辅导"),
    ("mental health", "mental", "心理", "精神健康", "身心健康"),
    ("clinic", "診所", "诊所"),
    ("support", "help", "resource", "資源", "资源", "支持"),
    ("student", "學生", "学生"),
    ("polyu", "理大", "港理工"),
    ("appointment", "預約", "预约"),
    ("phone", "電話", "电话", "contact"),
    ("address", "地址", "location"),
    ("hours", "開放時間", "开放时间", "營業時間", "营业时间"),
    ("coffee", "cafe", "café", "咖啡", "咖啡廳", "咖啡厅"),
    ("dining", "restaurant", "canteen", "food", "餐廳", "餐厅", "飯堂", "饭堂"),
)


def _terms(value: str) -> set[str]:
    normalized = value.casefold()
    terms = set(_LATIN_WORD.findall(normalized))
    for run in _HAN_RUN.findall(normalized):
        if len(run) == 1:
            terms.add(run)
        else:
            terms.update(run[index : index + 2] for index in range(len(run) - 1))
    return terms


class PolyUResourceRetriever:
    def __init__(self, data_path: str | Path | None = None):
        self.data_path = Path(data_path) if data_path else (
            Path(__file__).resolve().parents[1]
            / "data"
            / "knowledge_base"
            / "raw"
            / "polyu"
            / "places.json"
        )
        with self.data_path.open(encoding="utf-8") as data_file:
            records = json.load(data_file)
        if not isinstance(records, list):
            raise ValueError("PolyU knowledge data must be a JSON list")

        self.records: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for record in records:
            if not isinstance(record, dict):
                continue
            record_id = record.get("id")
            if not isinstance(record_id, str) or record_id in seen_ids:
                continue
            if not isinstance(record.get("rag_text"), str) or not record["rag_text"].strip():
                continue
            seen_ids.add(record_id)
            self.records.append(record)

        self._record_terms = [
            _terms(" ".join(self._searchable_values(record))) for record in self.records
        ]

    @staticmethod
    def _searchable_values(record: dict[str, Any]) -> list[str]:
        values = [
            record.get("rag_text", ""),
            record.get("name_zh", ""),
            record.get("name_en", ""),
            record.get("category", ""),
            record.get("subcategory", ""),
            record.get("audience_zh", ""),
            record.get("scope", ""),
        ]
        tags = record.get("tags", [])
        if isinstance(tags, list):
            values.extend(tag for tag in tags if isinstance(tag, str))
        return [value for value in values if isinstance(value, str)]

    @staticmethod
    def _expand_query(query: str) -> str:
        query_folded = query.casefold()
        expansions = [query]
        for aliases in _QUERY_ALIASES:
            if any(alias.casefold() in query_folded for alias in aliases):
                expansions.extend(aliases)
        return " ".join(expansions)

    def retrieve(self, query: str, limit: int = 3) -> list[dict[str, Any]]:
        if not isinstance(query, str) or not query.strip() or limit <= 0:
            return []
        query_folded = query.casefold()
        if not any(term in query_folded for term in _RESOURCE_INTENT_TERMS):
            return []

        query_terms = _terms(self._expand_query(query))
        if not query_terms or not self.records:
            return []
        coffee_query = "coffee" in query_folded or "咖啡" in query_folded

        document_frequency: dict[str, int] = {}
        for terms in self._record_terms:
            for term in terms:
                document_frequency[term] = document_frequency.get(term, 0) + 1

        scored_records = []
        total_records = len(self.records)
        for record, terms in zip(self.records, self._record_terms):
            if coffee_query:
                record_text = " ".join(self._searchable_values(record)).casefold()
                if "咖啡" not in record_text and "coffee" not in record_text:
                    continue
            matched_terms = query_terms & terms
            if not matched_terms:
                continue
            score = sum(
                math.log1p(total_records / document_frequency[term])
                for term in matched_terms
            )
            scored_records.append((score, record["id"], record))

        scored_records.sort(key=lambda item: (-item[0], item[1]))
        return [record for _, _, record in scored_records[:limit]]