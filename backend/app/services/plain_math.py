"""หน้าเว็บแสดง LaTeX ไม่ได้ ถ้าโมเดลเผลอใส่มา แปลงเป็นอักขระธรรมดา

ระวัง: วิชาโปรแกรมใช้ $ และ \\ เป็นปกติ ($match ของ MongoDB, ตัวแปร PHP, \\d ใน regular expression)
จึงแปลงเฉพาะที่เป็นสมการชัด ๆ เท่านั้น
"""
import re

SYMBOLS = {"times": "×", "cdot": "·", "div": "÷", "pm": "±", "approx": "≈", "neq": "≠", "leq": "≤", "geq": "≥",
           "le": "≤", "ge": "≥", "Delta": "Δ", "theta": "θ", "pi": "π", "omega": "ω", "mu": "μ", "alpha": "α",
           "beta": "β", "lambda": "λ", "Omega": "Ω", "sum": "Σ", "rightarrow": "→", "Rightarrow": "⇒", "to": "→",
           "infty": "∞", "degree": "°"}
COMMANDS = r"\\(?:[dt]?frac|sqrt|text|mathrm|mathbf|boxed|left|right|displaystyle|circ|" + "|".join(SYMBOLS) + r")(?![A-Za-z])"
LATEX = re.compile(COMMANDS)
POWERS = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
CODE = re.compile(r"(```.*?```|`[^`\n]*`)", re.S)
# $$…$$  \[…\]  \(…\) เป็นสมการแน่นอน ส่วน $…$ ต้องผ่านการตรวจอีกชั้น
BLOCK = re.compile(r"\$\$(.+?)\$\$|\\\[(.+?)\\\]|\\\((.+?)\\\)", re.S)
INLINE = re.compile(r"(?<![\w$])\$(?=[^\s$])([^$\n]*?[^\s$\\])\$(?![\w$])")
THAI = re.compile(r"[ก-๙]")
EQUATION = re.compile(r"[A-Za-zΔθ0-9 ()+\-*/.,^_{}]+=[A-Za-zΔθ0-9 ()+\-*/.,^_{}]+")


def _group(part: str) -> str:
    return part if re.fullmatch(r"[\w.]+", part) else f"({part})"


def _convert(text: str) -> str:
    for _ in range(3):  # เศษส่วนและรากซ้อนกันได้
        text = re.sub(r"\\[dt]?frac\{([^{}]*)\}\{([^{}]*)\}", lambda m: f"{_group(m[1])}/{_group(m[2])}", text)
        text = re.sub(r"\\sqrt\{([^{}]*)\}", r"√(\1)", text)
        text = re.sub(r"\\(?:text|mathrm|mathbf|boxed)\{([^{}]*)\}", r"\1", text)
    text = text.replace(r"^\circ", "°")
    for name, symbol in SYMBOLS.items():
        text = re.sub(r"\\" + name + r"(?![A-Za-z])", symbol, text)
    text = re.sub(r"\^\{?(\d+)\}?", lambda m: m[1].translate(POWERS), text)
    text = re.sub(r"_\{([^{}]*)\}", r"_\1", text)
    text = re.sub(r"\\(?:left|right|displaystyle)(?![A-Za-z])", "", text)
    return re.sub(r"\\[,;!]", " ", text)


def _inline(match: re.Match) -> str:
    inner = match[1]
    if THAI.search(inner) or not (LATEX.search(inner) or "^" in inner or EQUATION.fullmatch(inner)):
        return match[0]
    return _convert(inner)


def clean(text: str) -> str:
    """ไม่แตะโค้ด ข้อความที่ไม่ใช่สมการคงเดิมทุกตัวอักษร"""
    parts = CODE.split(text)
    for i in range(0, len(parts), 2):
        part = BLOCK.sub(lambda m: _convert(next(g for g in m.groups() if g is not None)), parts[i])
        part = INLINE.sub(_inline, part)
        parts[i] = _convert(part) if LATEX.search(part) else part
    return "".join(parts)
