"""หน้าเว็บแสดง LaTeX ไม่ได้ ถ้าโมเดลเผลอใส่มา แปลงเป็นอักขระธรรมดา"""
import re

SYMBOLS = {r"\times": "×", r"\cdot": "·", r"\div": "÷", r"\pm": "±", r"\approx": "≈", r"\neq": "≠", r"\leq": "≤",
           r"\geq": "≥", r"\le": "≤", r"\ge": "≥", r"\Delta": "Δ", r"\theta": "θ", r"\pi": "π", r"\omega": "ω",
           r"\mu": "μ", r"\alpha": "α", r"\beta": "β", r"\lambda": "λ", r"\Omega": "Ω", r"\sum": "Σ",
           r"\rightarrow": "→", r"\Rightarrow": "⇒", r"\to": "→", r"\infty": "∞", r"\degree": "°", r"^\circ": "°"}
POWERS = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
CODE = re.compile(r"(```.*?```|`[^`\n]*`)", re.S)
MATH = re.compile(r"\$\$(.+?)\$\$|\$([^$\n]+?)\$|\\\[(.+?)\\\]|\\\((.+?)\\\)", re.S)
LATEX = re.compile(r"\\[a-zA-Z]+|[\^_]\{")


def _group(part: str) -> str:
    return part if re.fullmatch(r"[\w.]+", part) else f"({part})"


def _convert(text: str) -> str:
    for _ in range(3):  # เศษส่วนและรากซ้อนกันได้
        text = re.sub(r"\\[dt]?frac\{([^{}]*)\}\{([^{}]*)\}", lambda m: f"{_group(m[1])}/{_group(m[2])}", text)
        text = re.sub(r"\\sqrt\{([^{}]*)\}", r"√(\1)", text)
        text = re.sub(r"\\(?:text|mathrm|mathbf|boxed)\{([^{}]*)\}", r"\1", text)
    for name in sorted(SYMBOLS, key=len, reverse=True):
        text = text.replace(name, SYMBOLS[name])
    text = re.sub(r"\^\{?(\d+)\}?", lambda m: m[1].translate(POWERS), text)
    text = re.sub(r"_\{([^{}]*)\}", r"_\1", text)
    text = re.sub(r"\\(?:left|right|displaystyle)", "", text)
    return re.sub(r"\\[,;! ]", " ", text).replace("\\\\", "\n")


def clean(text: str) -> str:
    """ไม่แตะโค้ด และไม่แตะเครื่องหมาย $ ที่ไม่ใช่สมการ (เช่น ตัวแปรหรือราคา)"""
    parts = CODE.split(text)
    for i in range(0, len(parts), 2):
        part = MATH.sub(lambda m: _convert(next(g for g in m.groups() if g is not None)), parts[i])
        parts[i] = _convert(part) if LATEX.search(part) else part
    return "".join(parts)
