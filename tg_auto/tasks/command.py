"""Single-command bot workflow, configured per task."""
from __future__ import annotations
import re
from tg_auto.result import Status, TaskResult

def classify_reply(text: str, task) -> TaskResult:
    if any(word in text for word in task.failure_keywords):
        return TaskResult(Status.FAILED, "Bot reply indicates failure")
    if any(word in text for word in task.already_keywords):
        return TaskResult(Status.ALREADY_DONE, "Already checked in today.")
    if any(word in text for word in task.success_keywords):
        match = re.search(task.reward_pattern, text, re.IGNORECASE) if task.reward_pattern else None
        detail = "Check-in verified."
        if match and match.group(1) is not None:
            reward = match.group(1)
            detail = f"Check-in verified: {reward}"
        return TaskResult(Status.SUCCESS, detail)
    return TaskResult(Status.FAILED, "Unknown bot reply; no retry attempted")

async def run(client, entity, task, *, preview=False) -> TaskResult:
    if preview:
        return TaskResult(Status.PREVIEW, "Command not sent")
    async with client.conversation(entity, timeout=task.reply_timeout) as conversation:
        sent = await conversation.send_message(task.command)
        reply = await conversation.get_response(sent)
        text = (reply.raw_text or "").strip()
        print(f"Bot reply: {text!r}", flush=True)
        return classify_reply(text, task)
