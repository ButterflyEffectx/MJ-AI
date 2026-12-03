"""คำถามแบบใช่/ไม่ใช่ ด้วย gemini-decision-1 ซึ่งคืนค่าความน่าจะเป็น"""
from .. import config, prompts
from . import gemini


class DecisionUnavailable(Exception):
    pass


def nouls(text: str, instructions: list[str]) -> list[float]:
    """ความน่าจะเป็นว่า "ใช่" ของแต่ละคำถาม (เรียกครั้งเดียว)"""
    questions = {f"q{i}": {"type": "noul", "instructions": item} for i, item in enumerate(instructions)}
    try:
        result = gemini.client().decisions.create(
            model=config.DECISION_MODEL, input=text, questions=questions)
        return [result.answers[f"q{i}"].noul for i in range(len(instructions))]
    except Exception as exc:  # API ใหม่ ชนิด error ไม่นิ่ง ให้ผู้เรียกตัดสินว่าจะถอยอย่างไร
        raise DecisionUnavailable(f"{type(exc).__name__}: {str(exc)[:300]}") from exc


def same_probabilities(query: str, candidates: list[str]) -> list[float]:
    """ความน่าจะเป็นว่าแต่ละคำถามเดิมเป็นเรื่องเดียวกับคำถามใหม่"""
    return nouls(f"คำถามใหม่: {query}",
                  [f"{prompts.SAME_DECISION}\n\nคำถามเดิม: {old}" for old in candidates])


def teacher_matter_probability(question: str) -> float:
    return nouls(f"คำถามของนักศึกษา: {question}", [prompts.TEACHER_MATTER])[0]


def time_sensitive_probability(question: str, answer: str) -> float:
    return nouls(f"คำถาม: {question}\nคำตอบของอาจารย์: {answer}", [prompts.TIME_SENSITIVE])[0]
