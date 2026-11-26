"""Small deterministic search and quiz helpers for the offline demo."""

import re
import unicodedata
from difflib import SequenceMatcher


def normalize_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "").lower()
    return re.sub(r"[\s\W_]+", "", value, flags=re.UNICODE)


def search_rules(query: str, rules: list[dict], limit: int = 5) -> list[dict]:
    """Rank local rules by explicit aliases and keyword overlap."""
    normalized_query = normalize_text(query)
    if not normalized_query:
        return []

    ranked: list[tuple[int, dict]] = []
    for rule in rules:
        aliases = [normalize_text(item) for item in rule.get("aliases", []) if item]
        title = normalize_text(rule.get("title", ""))
        keywords = [normalize_text(item) for item in rule.get("keywords", []) if item]
        score = 0

        for alias in aliases:
            if alias and alias in normalized_query:
                score = max(score, 10 + min(len(alias), 8))
            elif alias and normalized_query in alias:
                score = max(score, 6)

        if title and title in normalized_query:
            score = max(score, 12)
        if normalized_query and normalized_query in title:
            score = max(score, 6)

        matched_keywords = sum(1 for keyword in keywords if keyword and keyword in normalized_query)
        score += min(matched_keywords, 4) * 2

        # Chinese phrases are not whitespace-tokenized; character similarity is
        # only a low-weight fallback after explicit terms have been checked.
        if score == 0:
            candidates = [title, *aliases]
            similarity = max((SequenceMatcher(None, normalized_query, term).ratio() for term in candidates if term), default=0)
            if similarity >= 0.55:
                score = round(similarity * 4)

        if score > 0:
            ranked.append((score, rule))

    ranked.sort(key=lambda item: (-item[0], item[1]["title"]))
    return [rule for _, rule in ranked[:limit]]


def analyze_scenario(description: str, rules: list[dict], limit: int = 3) -> dict:
    matches = search_rules(description, rules, limit=limit)
    if not matches:
        return {
            "status": "needs_context",
            "summary": "暂时没有在本地规则库中找到明确匹配项。",
            "matches": [],
            "next_questions": [
                "补充球员当时是否控制球、球在前场还是后场。",
                "说明动作发生顺序，以及球是否已离手或触及篮圈。",
                "写出比赛计时、球权和犯规接触等关键信息。",
            ],
        }
    return {
        "status": "matched",
        "summary": "本地关键词匹配到以下规则。匹配结果用于学习参考，不等同于正式裁判判罚。",
        "matches": matches,
        "next_questions": [
            "动作发生前，哪支球队控制球？",
            "请按时间顺序描述球员和球的位置变化。",
            "如果涉及身体接触，请说明接触位置、方向和影响。",
        ],
    }


def score_answers(questions: list[dict], answers: list[int | None]) -> dict:
    correct = 0
    missed_rule_ids: list[str] = []
    for index, question in enumerate(questions):
        answer = answers[index] if index < len(answers) else None
        if answer == question["answer_index"]:
            correct += 1
        elif question.get("rule_id"):
            missed_rule_ids.append(question["rule_id"])
    total = len(questions)
    return {
        "correct": correct,
        "total": total,
        "percentage": round(correct * 100 / total) if total else 0,
        "missed_rule_ids": missed_rule_ids,
    }


