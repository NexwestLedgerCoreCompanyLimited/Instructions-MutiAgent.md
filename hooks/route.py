"""Conservative prompt hints for hosts with UserPromptSubmit."""

import re

# First match wins. A correction or requested review takes priority over execution.
RULES = {
    "steerability-reanchor": (
        r"^(?:no[,! ]|actually\b|instead\b|revert\b|stop that\b|เปลี่ยนใจ|ไม่ใช่|เอาใหม่|ขอเปลี่ยน)"
        r"|\bi (?:know i )?said\b.{0,100}\bbut\b|\bkeep\b.{0,80}\binstead\b"
    ),
    "audit-mode": r"^audit\b|\b(?:review|audit|inspect)\b.{0,60}\b(?:diff|patch|code|pull request)\b|ตรวจ(?:สอบ)?\s*(?:diff|โค้ดก่อน)|รีวิวโค้ด",
    "bounded-read": (
        r"\b(?:where is|find|locate)\b.{0,80}\b(?:defined|definition|symbol|declaration|callers)\b"
        r"|\b(?:large|huge|long|[\d,]+-line)\s+(?:test )?(?:log|file)\b|\boutline (?:the |this )?(?:file|source)\b"
        r"|หา(?:นิยาม|ตำแหน่ง|จุดเรียก)|(?:อ่าน|ค้น).{0,40}(?:บรรทัด|ไฟล์ใหญ่|log ใหญ่)"
    ),
    "process-control": (
        r"\b(?:start|stop|restart|monitor|launch|shut down|check)\b.{0,70}\b(?:server|watcher|daemon|port|background job)\b"
        r"|\bport \d+ .{0,30}(?:busy|in use)|\b(?:npm run dev|pnpm dev|yarn dev|vite dev)\b"
        r"|(?:เปิด|ปิด|เช็ก|เช็ค|ตรวจ|รัน|หยุด).{0,35}(?:เซิร์ฟเวอร์|server|พอร์ต|watcher)"
    ),
    "web-retrieval": (
        r"\b(?:latest|current|verify|check|search)\b.{0,75}\b(?:release|url|link|docs|documentation|version|lts|web|online)\b"
        r"|\b(?:browse the web|official docs|release notes|web search)\b"
        r"|เวอร์ชันล่าสุด|เอกสารทางการ|ค้นเว็บ|ตรวจ(?:สอบ)?ลิงก์"
    ),
    "exec-build-test": (
        r"^(?:build|test|lint|typecheck|compile)\b|\b(?:run|rerun|diagnose|fix)\b.{0,55}\b(?:tests?|suite|build|lint|typecheck|compiler)\b"
        r"|\b(?:npm test|pytest|cargo test|go test|compiler error)\b"
        r"|(?:รัน|แก้).{0,35}(?:เทสต์|ทดสอบ|tests?|lint|build|คอมไพล์)"
    ),
    "data-security-ui-qa": (
        r"\b(?:migration|rollover|timezone|rounding|currency|authentication|authorization|path traversal|accessibility|clipping)\b"
        r"|\b(?:upload|canvas|dragging|overlap|persisted data)\b|อัปโหลด|เขตเวลา|สิทธิ์เข้าถึง|ทับกัน|ล้นจอ"
    ),
}


def route(prompt):
    text = prompt.strip().lower()[:8192]
    if re.match(r"^(?:translate|summarize|explain the phrase|แปล|สรุป)", text):
        return None
    for name, pattern in RULES.items():
        if name == "web-retrieval" and re.search(
            r"\b(?:do not|don't|never|no) (?:browse|browsing|search|web)|offline only|local only|ห้ามค้น|ไม่ต้องค้น", text
        ):
            continue
        if re.search(pattern, text):
            return name
    return None
