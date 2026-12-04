"""ตัวแปลงสมการต้องแปลง LaTeX และต้องไม่ทำลายโค้ดของวิชาโปรแกรม (ให้รันผ่าน test_all.sh)"""
import sys

from app.services.plain_math import clean

CHANGED = {
    r"สูตรคือ $s = ut + \frac{1}{2}at^2$ ครับ": "สูตรคือ s = ut + 1/2at² ครับ",
    r"$$v = \sqrt{u^{2} + 2as}$$": "v = √(u² + 2as)",
    r"แรง $F = m \times a$ นะ": "แรง F = m × a นะ",
    r"มุม $\theta = 30^\circ$": "มุม θ = 30°",
    r"จาก $v = u + at$ ได้": "จาก v = u + at ได้",
    r"พื้นที่ $x^2$ หน่วย": "พื้นที่ x² หน่วย",
}
KEPT = [
    "ความแตกต่างระหว่าง **$match** กับ **$group** สรุปได้ดังนี้",
    "ใช้ $match ก่อน $group เสมอ",
    "db.sales.aggregate([{ $match: {a: 1} }, { $group: { _id: '$item', n: { $sum: 1 } } }])",
    "ตัวดำเนินการ $gt, $lt และ $regex",
    "ใน PHP เขียน $x = $y + 1; แล้ว echo $x",
    r"รูปแบบ ^\d{3}-\w+$ หมายถึงตัวเลขสามตัว",
    r"ใช้ \s และ \b ร่วมกับ ^2 ได้",
    r"ไฟล์อยู่ที่ C:\temp\new",
    "ราคา 5$ และ 10$ ครับ",
    "```js\ndb.a.find({ age: { $gt: 20 } })\n```",
    "ในโค้ด `$match` และ `$group`",
]
failed = 0
for text, want in CHANGED.items():
    got = clean(text)
    failed += got != want
    print(f"{'ผ่าน' if got == want else 'ไม่ผ่าน'} แปลง {text!r} → {got!r}")
for text in KEPT:
    got = clean(text)
    failed += got != text
    print(f"{'ผ่าน' if got == text else 'ไม่ผ่าน'} คงเดิม {text!r}" + ("" if got == text else f" → {got!r}"))
total = len(CHANGED) + len(KEPT)
print(f"ผ่าน {total - failed}/{total}")
sys.exit(1 if failed else 0)
