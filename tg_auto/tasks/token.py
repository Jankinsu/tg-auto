"""Existing two-level token claim; menu verification preserved."""
from __future__ import annotations
import asyncio
import re
from tg_auto.result import Status, TaskResult

ENTRY_PATTERNS = (
    re.compile(r"^点击领取余额$"),
    re.compile(r"^领每日\s*\d+(?:\.\d+)?\s*万$"),
)
DAILY_PATTERN = re.compile(r"^点击领取每日\s*\d+(?:\.\d+)?万?\s*token$", re.IGNORECASE)
POLL_INTERVAL = 0.7
WAIT_SECONDS = 15


def clickable_buttons(message):
    if message is None or not message.buttons:
        return []
    return [button for row in message.buttons for button in row if button.data is not None]


def signature(message):
    return tuple((b.text, b.data) for b in clickable_buttons(message))


def entry_core(text):
    # Ignore decorative symbols (including emoji) at either edge of the label.
    # Keep the semantic text intact to avoid matching unrelated callbacks.
    return re.sub(r"^[\W_]+|[\W_]+$", "", text)


def find_entry(message):
    buttons = clickable_buttons(message)
    matches = [b for b in buttons if any(p.fullmatch(entry_core(b.text)) for p in ENTRY_PATTERNS)]
    if len(matches) == 1:
        return matches[0]
    if matches:
        return None
    # The home button sometimes displays today's claim status, but remains the
    # navigation entry. Only treat it as such when it is unambiguous.
    matches = [b for b in buttons if "已领取" in b.text and "奖励" in b.text]
    if len(matches) == 1:
        return matches[0]
    return None


def daily_state(message):
    buttons = clickable_buttons(message)
    # Identify the secondary screen by its 'return to main panel' control.
    if not any(b.text.strip() == "返回主面板" for b in buttons):
        return "not-secondary", None
    choices = [b for b in buttons if DAILY_PATTERN.fullmatch(b.text.strip())]
    claimed = [b for b in buttons if "已领取" in b.text and ("次日" in b.text or "每日" in b.text or "token" in b.text.lower())]
    if len(claimed) == 1:
        return "already-claimed", None
    if len(choices) == 1:
        return "available", choices[0]
    return "unknown", None


async def most_recent_bot_message(client, entity, min_id=0):
    messages = await client.get_messages(entity, limit=10)
    for message in messages:
        if not message.out and message.id >= min_id and message.buttons:
            return message
    return None


async def wait_for_menu(client, entity, start_id, timeout=WAIT_SECONDS):
    deadline = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < deadline:
        msg = await most_recent_bot_message(client, entity, min_id=start_id)
        if msg:
            return msg
        await asyncio.sleep(POLL_INTERVAL)
    raise TimeoutError("No new bot menu appeared after /start")


async def wait_for_secondary(client, entity, original_id, timeout=WAIT_SECONDS):
    deadline = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < deadline:
        msg = await client.get_messages(entity, ids=original_id)
        if daily_state(msg)[0] != "not-secondary":
            return msg
        # Some bots send another message instead of editing the current one.
        newer = await most_recent_bot_message(client, entity, min_id=original_id + 1)
        if newer and daily_state(newer)[0] != "not-secondary":
            return newer
        await asyncio.sleep(POLL_INTERVAL)
    raise TimeoutError("Could not confirm the secondary menu")


async def wait_for_claimed(client, entity, message_id, timeout=WAIT_SECONDS):
    deadline = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < deadline:
        msg = await client.get_messages(entity, ids=message_id)
        state, _ = daily_state(msg)
        if state == "already-claimed":
            return
        newer = await most_recent_bot_message(client, entity, min_id=message_id + 1)
        if newer and daily_state(newer)[0] == "already-claimed":
            return
        await asyncio.sleep(POLL_INTERVAL)
    raise TimeoutError("Clicked the daily claim but could not verify the claimed state")



async def run(client, entity, task, *, preview=False) -> TaskResult:
    sent = await client.send_message(entity, "/start")
    home = await wait_for_menu(client, entity, sent.id)
    print(f"Home menu: message {home.id}", flush=True)
    entry = find_entry(home)
    if entry is None:
        raise RuntimeError("Could not uniquely identify the home-page reward entry")
    await entry.click()
    secondary = await wait_for_secondary(client, entity, home.id)
    state, claim_button = daily_state(secondary)
    print(f"Secondary menu: message {secondary.id}; status={state}", flush=True)
    if state == "unknown":
        raise RuntimeError("Secondary menu format changed; no claim was attempted")
    if preview:
        return TaskResult(Status.PREVIEW, "Navigation test complete. Did not click the daily claim button.")
    if state == "already-claimed":
        return TaskResult(Status.ALREADY_DONE, "Already claimed today; no duplicate claim attempted.")
    if state != "available" or claim_button is None:
        raise RuntimeError("The daily claim button was not uniquely identified")
    await claim_button.click()
    await wait_for_claimed(client, entity, secondary.id)
    return TaskResult(Status.SUCCESS, "Daily claim verified: secondary menu reports already claimed.")
