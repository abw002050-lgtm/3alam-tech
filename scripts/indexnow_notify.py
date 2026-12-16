#!/usr/bin/env python3
# ===== IndexNow: إبلاغ محركات البحث فور النشر =====
# يعمل بعد بناء الموقع مباشرة (Netlify post-build hook) ويرسل إشعارًا
# لكل المقالات المنشورة في هذا البناء، فتُفهرَس بسرعة أكبر.
#
# لماذا هذا أفضل من التنفيذ داخل المتصفح:
#   - التنفيذ في المتصفح يعني أن صفحة لا يزورها أحد لا تُبلَّغ أبدًا.
#   - هذا السكربت يعمل على الخادم لكل مقالة فور النشر، بلا زائر.
#
# متطلبات IndexNow: المفتاح يجب أن يكون متاحًا على النطاق
# (يُنشر تلقائيًا من ملف ff23a3253b51844954e5d18c140e04f7.txt).

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

SITE = os.environ.get("SITE_URL", "https://3alam-tech.netlify.app").rstrip("/")
KEY_FILE = "ff23a3253b51844954e5d18c140e04f7.txt"
SITE_DIR = os.environ.get("SITE_DIR", "_site")
ENDPOINTS = [
    "https://api.indexnow.org/indexnow",
    "https://www.bing.com/indexnow",
]


def collect_urls():
    """يستخرج كل روابط المقالات من خريطة الموقع المولّدة."""
    urls = []
    sitemap = os.path.join(SITE_DIR, "sitemap.xml")
    if os.path.exists(sitemap):
        with open(sitemap, encoding="utf-8") as fh:
            body = fh.read()
        for loc in re.findall(r"<loc>(.*?)</loc>", body):
            urls.append(loc.strip())
    if not urls:
        # شبكة أمان: امسح مجلد المقالات لو لم تتوفر الخريطة
        posts_dir = os.path.join(SITE_DIR, "shuroohat")
        for root, _dirs, files in os.walk(posts_dir):
            for name in files:
                if name.endswith(".html"):
                    rel = os.path.relpath(os.path.join(root, name), SITE_DIR)
                    urls.append(f"{SITE}/{rel}")
    return urls


def post(payload):
    """يُرسل الإشعار إلى كل نقاط IndexNow حتى لو فشل بعضها."""
    data = json.dumps(payload).encode("utf-8")
    last_error = None
    for endpoint in ENDPOINTS:
        req = urllib.request.Request(
            endpoint,
            data=data,
            headers={
                "Content-Type": "application/json; charset=utf-8",
                "User-Agent": "3alam-tech-indexnow/1.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                print(f"  [IndexNow] {endpoint} -> {resp.status}")
                return True
        except urllib.error.HTTPError as exc:
            # 202 = مقبول، 400/422 = مرفوض (قد يكون قديمًا)
            last_error = exc
            print(f"  [IndexNow] {endpoint} -> HTTP {exc.code}")
            if exc.code in (202, 200):
                return True
        except Exception as exc:  # شبكة/مهلة
            last_error = exc
            print(f"  [IndexNow] {endpoint} -> {type(exc).__name__}")
    if last_error:
        print(f"  [IndexNow] تعذّر الإرسال: {last_error}")
    return False


def main():
    if not os.path.exists(os.path.join(SITE_DIR, "sitemap.xml")) and not os.path.isdir(
        os.path.join(SITE_DIR, "shuroohat")
    ):
        print("[IndexNow] لا يوجد بناء جاهز — تخطّي.")
        return 0

    urls = collect_urls()
    if not urls:
        print("[IndexNow] لم يُعثر على روابط — تخطّي.")
        return 0

    payload = {
        "host": urllib.parse.urlparse(SITE).netloc,
        "key": KEY_FILE.replace(".txt", ""),
        "keyLocation": f"{SITE}/{KEY_FILE}",
        "urlList": urls,
    }
    print(f"[IndexNow] إرسال {len(urls)} رابط إلى محركات البحث...")
    post(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
