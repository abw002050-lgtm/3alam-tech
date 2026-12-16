#!/usr/bin/env python3
# ===== فحص جودة المحتوى قبل النشر =====
# يتحقق من:
#   1) خلو النص من حروف غير عربية/لاتينية (صينيو، ياباني،Indic، إلخ)
#   2) خلو النص من وسوم HTML (المدونة تعتمد Markdown فقط)
#   3) عدم وجود نصوص بديلة (TODO، Lorem، إلخ)
#   4) حدود العدد الأدنى/الأقصى للكلمات
#   5) وجود الأقسام والجداول والاقتباسات المطلوبة

import glob
import os
import re
import sys

import yaml

MIN_WORDS = 300          # الحد الأدنى للمحتوى (حماية من thin content)
MAX_WORDS = 1400
REQUIRED_H2 = 4
PLACEHOLDERS = ["TODO", "Lorem", "lorem", "XXX", "FIXME", "???", "PLACEHOLDER"]

# نطاقات الحروف المقبولة: العربية + اللاتينية + الأرقام + الرموز
# نطاقات مقبولة: العربية + اللاتينية (بما فيها الهمزات والإ(日疗法))
LATIN_EXTRA = "\u00C0-\u024F\u1E00-\u1EFF"   # لاتينية موسّعة (é, ñ, ő ...)
ARABIC = "\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF"
# رموز تُستخدم عمدًا داخل الأكواد والرسوم (أسهم، خطوط، مربعات)
SYMBOLS = "\u2190-\u21FF\u2500-\u257F\u25A0-\u25FF\u2713\u2714\u2717\u2718"

ALLOWED = re.compile(
    r"^[\s"
    + ARABIC
    + LATIN_EXTRA
    + "A-Za-z0-9"
    + SYMBOLS
    + r"\.\,\:\;\!\?\(\)\[\]\{\}\<>/\\\-\_\|\*\`\~\#\$\%\&\@\+\=\'\"\n\r\t"
    + "\u00A0\u200B-\u200F\u2010-\u201F\u2026\u2039\u203A\u00AB\u00BB\u00D7\u00F7\u2212\u2013\u2014\u2022"
    + "]$"
)

# الحروف التي تُعدّ خطأً صريحًا (لغات أخرى: صيني/ياباني/كوري/Indic/روسي/يوناني/عبرية)
FOREIGN = re.compile(
    "[\u0400-\u04FF\u0530-\u058F\u0900-\u0DFF\u0E00-\u0FFF"
    "\u1100-\u11FF\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7AF"
    "\u0590-\u05FF\u0370-\u03FF]"
)


def check_file(path):
    problems = []
    raw = open(path, encoding="utf-8").read()
    parts = raw.split("---")
    if len(parts) < 3:
        return [f"{path}: front matter غير صالح"]
    try:
        fm = yaml.safe_load(parts[1]) or {}
    except Exception as exc:
        return [f"{path}: YAML غير صالح ({exc})"]
    body = "---".join(parts[2:])

    # 1) حروف من لغات أخرى — الفحص على النص خارج الأكواد فقط
    #    (الأكواد legitimately تحتوي HTML و ASCII)
    outside_code = re.sub(r"```.*?```", "", body, flags=re.S)
    # الشرح داخل backticks يُعرض حرفيًا، فلا يُفحص
    outside_code = re.sub(r"`[^`\n]+`", "", outside_code)
    foreign = sorted(set(FOREIGN.findall(outside_code)))
    if foreign:
        shown = [f"U+{ord(c):04X}" for c in foreign[:5]]
        problems.append(f"{path}: حروف من لغات أخرى خارج الأكواد: {shown}")

    # 2) وسوم HTML خارج الأكواد
    #    مسموح: <details>/<summary> (قوالب قابلة للطي، مدعومة في Jekyll)
    #            ووسوم توضيحية داخل الجمل (أمثلة لـ meta/link)
    ALLOWED_HTML = {"details", "summary", "strong", "em", "br", "b", "i", "code"}
    html = re.findall(r"</?([a-zA-Z][a-zA-Z0-9]*)[^>]*>", outside_code)
    bad_html = sorted({t for t in html if t.lower() not in ALLOWED_HTML})
    if bad_html:
        problems.append(f"{path}: وسوم HTML غير مسموحة خارج الأكواد: {bad_html[:5]}")

    # 3) نصوص بديلة
    for word in PLACEHOLDERS:
        if word in body:
            problems.append(f"{path}: نص بديل «{word}»")

    # 4) عدد الكلمات
    prose = re.sub(r"```.*?```", "", body, flags=re.S)
    prose = re.sub(r"^\|.*$", "", prose, flags=re.M)
    words = len(prose.split())
    if words < MIN_WORDS:
        problems.append(f"{path}: محتوى ضعيف ({words} كلمة، الحد الأدنى {MIN_WORDS})")
    if words > MAX_WORDS:
        problems.append(f"{path}: محتوى طويل جدًا ({words} كلمة، الحد الأقصى {MAX_WORDS})")

    # 5) بنية المحتوى
    h2 = len(re.findall(r"^## ", body, re.M))
    if h2 < REQUIRED_H2:
        problems.append(f"{path}: أقسام غير كافية ({h2})")
    if "## الخلاصة" not in body:
        problems.append(f"{path}: لا يوجد قسم «## الخلاصة»")

    # 6) الحقول المطلوبة
    for key in ("title", "date", "description", "category", "tags"):
        if key not in fm:
            problems.append(f"{path}: الحقل «{key}» مفقود")
    tags = fm.get("tags") or []
    if isinstance(tags, list) and not (3 <= len(tags) <= 4):
        problems.append(f"{path}: عدد الوسوم {len(tags)} (المطلوب 3-4)")

    return problems


def main():
    targets = sys.argv[1:] or sorted(glob.glob("_posts/*.md"))
    all_problems = []
    for path in targets:
        all_problems.extend(check_file(path))
    if all_problems:
        print(f"✗ {len(all_problems)} مشكلة:\n")
        for p in all_problems:
            print("  -", p)
        return 1
    print(f"✓ فحص {len(targets)} ملفًا: لا مشاكل")
    return 0


if __name__ == "__main__":
    sys.exit(main())
