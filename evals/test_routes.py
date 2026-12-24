"""Exercise the shipped router against the original dataset and new requests."""

import json
import unittest
from pathlib import Path

from hooks.route import RULES, route


class RoutingTests(unittest.TestCase):
    def test_original_prompts(self):
        cases = Path(__file__).with_name("trigger_cases.jsonl")
        for line in cases.read_text(encoding="utf-8").splitlines():
            case = json.loads(line)
            with self.subTest(case=case["id"]):
                self.assertEqual(route(case["prompt"]), case["expected_skill"])

    def test_thai_and_unrelated_requests(self):
        cases = {
            "exec-build-test": "รัน unit tests ของโปรเจกต์ Python แล้วรายงาน exit code",
            "process-control": "เปิด dev server พอร์ต 8123 รอพร้อมแล้วปิด",
            "bounded-read": "อ่าน log สองหมื่นบรรทัดหา error แรก",
            "web-retrieval": "ตรวจเวอร์ชันล่าสุดจากเอกสารทางการ",
            "steerability-reanchor": "เปลี่ยนใจแล้ว เก็บ API เดิมและเอา cache ออก",
            "audit-mode": "ตรวจ diff ที่ stage ไว้ก่อน merge",
            "data-security-ui-qa": "แก้ฟอร์มอัปโหลดให้ตรวจชนิดไฟล์",
        }
        self.assertEqual(set(cases), set(RULES))
        for skill, prompt in cases.items():
            with self.subTest(prompt=prompt):
                self.assertEqual(route(prompt), skill)
        for prompt in (
            "สรุปผลทดสอบที่แนบมาโดยไม่ต้องรันซ้ำ",
            "Translate the phrase 'start the server' to Thai.",
            "Explain a TCP handshake.",
            "Do not browse, use the attached latest version list.",
            "Write a short changelog from these bullets.",
            "Rename the local variable count to total.",
            "Describe this screenshot.",
            "แปลข้อความนี้เป็นภาษาอังกฤษ",
        ):
            with self.subTest(prompt=prompt):
                self.assertIsNone(route(prompt))
