import json
import logging
import unittest
from unittest.mock import patch

from app.core.logging import JsonLogFormatter
from app.services.agent.config import _valid_model_config
from app.services.agent.nlu_zh import extract_dish_changes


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
