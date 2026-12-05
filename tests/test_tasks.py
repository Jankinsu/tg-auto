import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from tg_auto.result import Status
from tg_auto.task_config import parse_tasks, load_tasks
from tg_auto.tasks.command import classify_reply, run as run_command
from tg_auto.tasks.token import daily_state, find_entry, run as run_token
from tg_auto.session import session_lock


def command_task(**changes):
    cfg = dict(type="command", bot="@example_checkin_bot", command="/checkin",
               success_keywords=["成功"], already_keywords=["签到过", "签过到"],
               failure_keywords=["未成功", "没有签过到"], reward_pattern=r"(\d+(?:\.\d+)?\s*MB)")
    cfg.update(changes)
    return parse_tasks({"tasks": {"demo": cfg}})["demo"]


def button(text, data=b"callback"):
    return SimpleNamespace(text=text, data=data, click=AsyncMock())


def message(*buttons, id=1):
    return SimpleNamespace(id=id, out=False, buttons=[list(buttons)])


class ConfigTests(unittest.TestCase):
    def test_example(self):
        tasks = load_tasks(Path("config/tasks.toml.example"))
        self.assertEqual(tasks["ikuuu"].command, "/checkin")
        self.assertFalse(tasks["ikuuu"].enabled)

    def test_invalid_schedule(self):
        with self.assertRaises(ValueError):
            command_task(schedule="25:99")

    def test_invalid_keyword_list(self):
        for words in ([], [""]):
            with self.subTest(words=words), self.assertRaises(ValueError):
                command_task(success_keywords=words)

    def test_invalid_task_id(self):
        with self.assertRaises(ValueError):
            parse_tasks({"tasks": {"../bad": {"type": "token", "bot": "@bot"}}})

    def test_invalid_command(self):
        with self.assertRaises(ValueError):
            command_task(command="/checkin\n/start")

    def test_invalid_reward(self):
        with self.assertRaises(ValueError):
            command_task(reward_pattern="MB")


class CommandTests(unittest.TestCase):
    def test_success_and_reward(self):
        task = command_task()
        result = classify_reply("签到成功！获得了500MB 流量", task)
        self.assertEqual(result.status, Status.SUCCESS)
        self.assertIn("500MB", result.detail)

    def test_success_without_reward(self):
        self.assertEqual(classify_reply("成功！", command_task()).status, Status.SUCCESS)

    def test_already_done(self):
        for reply in ("您今天已经签到过了。", "您今天已经签过到了！"):
            self.assertEqual(classify_reply(reply, command_task()).status, Status.ALREADY_DONE)

    def test_failure_precedes_success(self):
        for reply in ("签到未成功", "没有签过到", "未知状态"):
            self.assertEqual(classify_reply(reply, command_task()).status, Status.FAILED)

    def test_different_bot_without_code_changes(self):
        task = command_task(bot="another_bot", command="/sign", success_keywords=["OK"],
                            already_keywords=["already"], failure_keywords=["failed"], reward_pattern="")
        self.assertEqual(task.bot, "@another_bot")
        self.assertEqual(classify_reply("OK", task).status, Status.SUCCESS)


class AsyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_command_preview_no_send(self):
        client = MagicMock()
        result = await run_command(client, object(), command_task(), preview=True)
        self.assertEqual(result.status, Status.PREVIEW)
        client.conversation.assert_not_called()

    async def test_command_sends_once(self):
        client = MagicMock()
        conversation = AsyncMock()
        conversation.get_response.return_value = SimpleNamespace(raw_text="您今天已经签过到了！")
        manager = MagicMock()
        manager.__aenter__ = AsyncMock(return_value=conversation)
        manager.__aexit__ = AsyncMock(return_value=False)
        client.conversation.return_value = manager
        result = await run_command(client, object(), command_task())
        self.assertEqual(result.status, Status.ALREADY_DONE)
        conversation.send_message.assert_awaited_once_with("/checkin")

    async def test_session_mutual_exclusion(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            async with session_lock(path):
                with self.assertRaises(TimeoutError):
                    async with session_lock(path, timeout=0.01):
                        self.fail("Lock should not be acquired twice")
            async with session_lock(path, timeout=0.1):
                pass

    async def test_token_already_claimed(self):
        client = AsyncMock()
        entry = button("点击领取余额")
        secondary = message(button("每日token已领取"), button("返回主面板"), id=2)
        client.send_message.return_value = SimpleNamespace(id=1)
        client.get_messages.side_effect = [[message(entry, id=2)], secondary]
        result = await run_token(client, object(), None)
        self.assertEqual(result.status, Status.ALREADY_DONE)
        entry.click.assert_awaited_once()
        client.send_message.assert_awaited_once()

    async def test_token_new_home_preview(self):
        client = AsyncMock()
        entry = button("🎁 领每日 500 万")
        claim = button("点击领取每日500万token")
        client.send_message.return_value = SimpleNamespace(id=1)
        client.get_messages.side_effect = [[message(entry, id=2)], message(claim, button("返回主面板"), id=2)]
        result = await run_token(client, object(), None, preview=True)
        self.assertEqual(result.status, Status.PREVIEW)
        entry.click.assert_awaited_once()
        claim.click.assert_not_called()

    async def test_token_claim_verified(self):
        client = AsyncMock()
        entry = button("领每日450万")
        claim = button("点击领取每日450万token")
        secondary = message(claim, button("返回主面板"), id=2)
        verified = message(button("每日token已领取"), button("返回主面板"), id=2)
        client.send_message.return_value = SimpleNamespace(id=1)
        client.get_messages.side_effect = [[message(entry, id=2)], secondary, verified]
        result = await run_token(client, object(), None)
        self.assertEqual(result.status, Status.SUCCESS)
        claim.click.assert_awaited_once()


class TokenTests(unittest.TestCase):
    def test_home_entry_variants(self):
        for label in ("🪙 领每日 500 万 ✨", "🎉 点击领取余额", "👨‍💻 领每日 500 万", "领每日 500 万 ✅", "🎁 领每日 500 万", "🎁领每日450万", "🎁️ 领每日 750 万", "点击领取余额", "领每日450万", "领每日750万", "领每日 450 万", "领每日1.5万", " 已领取每日奖励 "):
            with self.subTest(label=label):
                entry = button(label)
                self.assertIs(find_entry(message(button("其他"), entry)), entry)

    def test_home_entry_rejects_unrelated_or_ambiguous(self):
        for label in ("🎁 购买450万", "🎁 领每日450万额外奖励 ✨", "购买450万", "领每日450万元", "领每日450万额外奖励", "点击领取每日450万token"):
            with self.subTest(label=label):
                self.assertIsNone(find_entry(message(button(label))))
        self.assertIsNone(find_entry(message(button("领每日450万", data=None))))
        self.assertIsNone(find_entry(message(button("点击领取余额"), button("领每日450万"), button("已领取奖励"))))
        self.assertIsNone(find_entry(message(button("领每日450万"), button("领每日750万"))))

    def test_only_callback_button(self):
        self.assertIsNone(find_entry(message(button("点击领取余额", data=None))))
        self.assertEqual(daily_state(message(button("点击领取每日10万token")))[0], "not-secondary")

    def test_unambiguous_menu(self):
        self.assertIsNone(find_entry(message(button("点击领取余额"), button("点击领取余额"))))
        self.assertEqual(daily_state(message(button("返回主面板"), button("其他")))[0], "unknown")


if __name__ == "__main__":
    unittest.main()
