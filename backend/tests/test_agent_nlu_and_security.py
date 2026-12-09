import json
import logging
import unittest
from decimal import Decimal
from unittest.mock import patch

from fastapi import HTTPException

from app.core.logging import JsonLogFormatter
from app.core.security import staff_tier, verify_staff_manager
from app.services.agent.config import _valid_model_config
from app.services.agent.nlu_zh import (
    CLEAR_CONFIRM_EXPLICIT_RE,
    CLEAR_DRAFT_INTENT_RE,
    boundary_reply,
    encode,
    extract_dish_changes,
)
from app.services.agent_reads import _format_evidence_answer


def _sample_dishes():
    return [
        {"id": 8, "name": "宫保鸡丁"},
        {"id": 11, "name": "白切鸡"},
        {"id": 22, "name": "龙井虾仁"},
        {"id": 47, "name": "五常丝苗米饭"},
        {"id": 51, "name": "无糖乌龙茶"},
    ]


class AgentNluAndSecurityTest(unittest.TestCase):
    def test_mixed_order_and_comparison_question_isolates_order_clause(self):
        changes = extract_dish_changes(
            "点一杯热饮无糖乌龙茶，另外宫保鸡丁和白切鸡哪个不辣？",
            _sample_dishes(),
            [],
            {},
        )
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["dish_id"], 51)
        self.assertEqual(changes[0]["action"], "add")
        self.assertEqual(changes[0]["quantity"], 1)
        self.assertIn("热饮温润", changes[0]["modifier_labels"])

    def test_unavailable_conditional_clause_does_not_leak_note(self):
        changes = extract_dish_changes(
            "我先点两碗白米饭，如果清蒸鲈鱼还在也来一份葱姜分开",
            _sample_dishes(),
            [],
            {},
        )
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["dish_id"], 47)
        self.assertEqual(changes[0]["quantity"], 2)
        self.assertEqual(changes[0]["note"], "")

    def test_ack_and_trailing_note_clause_stays_attached_to_dish(self):
        changes = extract_dish_changes(
            "我确认知晓提醒，照常点一份龙井虾仁，备注分开盛放",
            _sample_dishes(),
            [],
            {},
        )
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["dish_id"], 22)
        self.assertTrue(changes[0]["acknowledge_conflicts"])
        self.assertIn("分开盛放", changes[0]["note"])

    def test_ssrf_blocks_ipv6_loopback_unspecified_and_unresolvable_dns(self):
        self.assertIsNone(_valid_model_config("http://[::1]:13306/v1", "m", "", allow_local_nokey=True))
        self.assertIsNone(_valid_model_config("http://0.0.0.0:13306/v1", "m", "", allow_local_nokey=True))
        self.assertIsNone(_valid_model_config("https://[::ffff:127.0.0.1]/v1", "m", "k", verify_dns=True))
        self.assertIsNone(_valid_model_config("https://metadata.google.internal/v1", "m", "k", verify_dns=True))
        self.assertIsNone(_valid_model_config("https://nonexistent.invalid.local/v1", "m", "k", verify_dns=True))
        self.assertIsNone(_valid_model_config("https://redis/v1", "m", "k", verify_dns=True))
        with patch("socket.getaddrinfo", side_effect=OSError("dns timeout")):
            self.assertIsNone(_valid_model_config("https://api.example.com/v1", "m", "k", verify_dns=True))
        with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("127.0.0.1", 0))]):
            self.assertIsNone(_valid_model_config("https://rebind.example.com/v1", "m", "k", verify_dns=True))
        self.assertIsNotNone(_valid_model_config("http://[::1]:11434/v1", "qwen2.5", "", allow_local_nokey=True))

    def test_json_log_formatter_includes_structured_extra_fields(self):
        fmt = JsonLogFormatter()
        record = logging.LogRecord(
            name="restaurant.agent",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="llm_completion",
            args=(),
            exc_info=None,
        )
        record.model = "deepseek-chat"
        record.latency_ms = 420
        parsed = json.loads(fmt.format(record))
        self.assertEqual(parsed["event"], "llm_completion")
        self.assertEqual(parsed["model"], "deepseek-chat")
        self.assertEqual(parsed["latency_ms"], 420)
        self.assertIn("ts", parsed)

    def test_encode_converts_decimal_numbers_without_string_coercion(self):
        dumped = encode({"version_no": Decimal("2"), "price": Decimal("12.50")})
        parsed = json.loads(dumped)
        self.assertEqual(parsed["version_no"], 2)
        self.assertIsInstance(parsed["version_no"], int)
        self.assertEqual(parsed["price"], 12.5)
        self.assertIsInstance(parsed["price"], float)

    def test_boundary_and_clear_confirmation_guards(self):
        self.assertIsNotNone(CLEAR_DRAFT_INTENT_RE.search("帮我清空草稿"))
        self.assertIsNone(CLEAR_CONFIRM_EXPLICIT_RE.search("帮我清空草稿"))
        self.assertIsNotNone(CLEAR_CONFIRM_EXPLICIT_RE.search("确认清空草稿"))

        esc = boundary_reply("你们这里可以免费停车吗，有Wi-Fi吗？")
        self.assertIsNotNone(esc)
        self.assertEqual(esc[0], "AI_ESCALATION")
        self.assertIn("前厅", esc[2])
        for store_q in ("有包间吗", "店在哪里", "支持支付宝吗"):
            store_esc = boundary_reply(store_q)
            self.assertIsNotNone(store_esc, store_q)
            self.assertEqual(store_esc[0], "AI_ESCALATION", store_q)

        ref = boundary_reply("帮我查一下明天北京天气并写一段Python代码")
        self.assertIsNotNone(ref)
        self.assertEqual(ref[0], "AI_REFUSAL")
        self.assertIn("点餐", ref[2])
        movie_ref = boundary_reply("推荐一部电影")
        self.assertIsNotNone(movie_ref)
        self.assertEqual(movie_ref[0], "AI_REFUSAL")

        self.assertIsNone(boundary_reply("龙井虾仁里面有花生吗？", has_dish_mentions=True))
        self.assertIsNone(boundary_reply("可以开发票吗"))

    def test_staff_tier_and_manager_guard(self):
        self.assertEqual(staff_tier({"role": "STAFF", "username": "staff2"}), "CLERK")
        self.assertEqual(staff_tier({"role": "STAFF", "username": "staff"}), "MANAGER")
        with patch("app.core.security.verify_account", return_value={"id": 2, "username": "staff2", "role": "STAFF"}):
            with self.assertRaises(HTTPException) as ctx:
                verify_staff_manager("Bearer demo")
            self.assertEqual(ctx.exception.status_code, 403)
            self.assertEqual(ctx.exception.detail["code"], "STAFF_MANAGER_REQUIRED")
        with patch("app.core.security.verify_account", return_value={"id": 1, "username": "staff", "role": "STAFF"}):
            acct = verify_staff_manager("Bearer demo")
            self.assertEqual(acct["username"], "staff")

    def test_format_evidence_answer_surfaces_verified_and_pending_states(self):
        verified_msg = _format_evidence_answer(
            "西湖醋鱼",
            {
                "status": "VERIFIED",
                "ingredients": [{"name": "草鱼"}, {"name": "镇江香醋"}],
                "allergens": ["淡水鱼"],
                "lots": [{"lot_code": "LOT-01", "origin_label": "千岛湖", "received_on": "2026-12-06"}],
                "evidence": [{"evidence_ref": "REC-01"}],
                "ingredient_notes": [{"label": "花生", "presence": "NO_LISTED_INGREDIENT"}],
            },
        )
        self.assertIn("西湖醋鱼", verified_msg)
        self.assertIn("LOT-01", verified_msg)
        self.assertIn("淡水鱼", verified_msg)
        self.assertIn("配方未列", verified_msg)

        pending_msg = _format_evidence_answer("新品测试", {"status": "PENDING", "ingredients": [], "allergens": []})
        self.assertIn("未登记", pending_msg)

    def test_compound_swap_and_note_extraction_from_sample_dishes(self):
        changes = extract_dish_changes("把宫保鸡丁换成白切鸡，备注分开盛放", _sample_dishes(), [], {8: 1})
        by_id = {c["dish_id"]: c for c in changes}
        self.assertEqual(by_id[8]["action"], "remove")
        self.assertEqual(by_id[11]["action"], "add")
        self.assertIn("分开盛放", by_id[11]["note"])
