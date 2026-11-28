"""CallTurnDriver: run a live call (Mode C) with any runtime adapter.

Each final caller utterance becomes a `voice` turn in the same per-person session the agent uses for email
and SMS. The reply streams back as `call.text` deltas (speech-filtered), so the caller hears the first words
while the agent is still writing. A barge-in interrupts the runtime; the next turn tells it what the caller
actually heard. When the call ends, a `post_call` turn lets the agent do its follow-ups with tools.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable
from typing import Any

from promptli.calls_live import LiveCall
from promptli_gateway.adapter import RuntimeAdapter, TextDelta, ToolActivity, TurnDone, TurnKind
from promptli_gateway.framing import (
    AddOwnerMarker,
    frame_call_dtmf,
    frame_call_guidance,
    frame_call_start,
    frame_call_turn,
    frame_escalation_update,
    frame_post_call,
    is_no_reply,
)
from promptli_gateway.speech import SpeechFilter

log = logging.getLogger("promptli.gateway.voice")

SORRY = "Sorry, I ran into a problem there. Could you say that again?"


class CallTurnDriver:
    def __init__(
        self,
        adapter: RuntimeAdapter,
        *,
        identity_name: str,
        get_session: Callable[[str], str | None],
        set_session: Callable[[str, str | None], None],
        post_call_turn: bool = True,
    ) -> None:
        self.adapter = adapter
        self.identity_name = identity_name
        self.get_session = get_session
        self.set_session = set_session
        self.post_call_turn = post_call_turn
        self.active: dict[str, LiveCall] = {}
        self.turns_completed = 0
        self.escalated: set[str] = set()  # calls the agent already asked to add the owner to (once per call)

    def live_call(self, call_id: str) -> LiveCall | None:
        return self.active.get(call_id)

    async def on_call(self, call: LiveCall) -> None:
        session_key = call.contact_key
        warm: Any = getattr(self.adapter, "warm", None)
        warming: asyncio.Task[Any] | None = None
        if callable(warm):  # start the runtime's session now; the greeting turn then skips the cold start
            pending: Any = warm(session_key, self.get_session(session_key))
            warming = asyncio.ensure_future(pending)
        await call.accept()
        self.active[call.call_id] = call
        info = {**call.incoming}
        header: str | None = None  # call context, sent with the first turn
        barge: dict[str, Any] | None = None
        guidance: list[str] = []  # owner steering to fold into the next reply
        guidance_notes: list[str] = []  # system notes (e.g. the owner was alerted) for the next reply
        guidance_turns: dict[str, str] = {}  # turn id -> guidance it carries (re-queued if never heard)
        interrupted: set[str] = set()  # turns the caller cut off: never apologise for them
        running: asyncio.Task[None] | None = None

        async def start_turn(turn_id: str, prompt: str) -> None:
            nonlocal running, header
            if running is not None and not running.done():
                await self.adapter.interrupt(session_key)
                running.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await running
            if header:
                prompt = f"{header}\n\n{prompt}"
                header = None
            running = asyncio.create_task(self._voice_turn(call, session_key, turn_id, prompt, interrupted))

        try:
            async for frame in call.frames():
                kind = frame.get("type")
                if kind == "call.start":
                    greet = bool(frame.get("greet"))
                    info["opening"] = frame.get("opening") or info.get("opening")
                    start = frame_call_start(info, greet=greet, identity_name=self.identity_name)
                    if greet:
                        await start_turn(str(frame.get("turn_id") or "t0"), start)
                    else:
                        header = start
                elif kind == "call.transcript" and frame.get("is_final") and frame.get("turn_id"):
                    prompt = frame_call_turn(str(frame.get("text") or ""), barge=barge)
                    barge = None
                    if guidance_notes:
                        prompt = "\n".join(guidance_notes) + "\n" + prompt
                        guidance_notes.clear()
                    if guidance:
                        prompt = "\n".join(frame_call_guidance(g) for g in guidance) + "\n" + prompt
                        guidance.clear()
                    await start_turn(str(frame["turn_id"]), prompt)
                elif kind == "call.guidance" and frame.get("text"):
                    if frame.get("turn_id"):  # the agent is idle: speak now
                        guidance_turns[str(frame["turn_id"])] = str(frame["text"])
                        await start_turn(str(frame["turn_id"]), frame_call_guidance(str(frame["text"])))
                    else:  # mid-reply: shape the next one
                        guidance.append(str(frame["text"]))
                elif kind == "call.barge_in":
                    barge = frame
                    cut = str(frame.get("turn_id") or "")
                    interrupted.add(cut)
                    if cut in guidance_turns and not str(frame.get("spoken_so_far") or "").strip():
                        guidance.append(guidance_turns.pop(cut))  # never heard: apply to the next reply
                    if running is not None and not running.done():
                        await self.adapter.interrupt(session_key)
                elif kind == "call.escalation":
                    rules: dict[str, Any] = info.get("escalation_rules") or {}
                    owner = str(rules.get("owner_name") or "the owner")
                    note = frame_escalation_update(frame, owner)
                    if note:
                        guidance_notes.append(note)
                elif kind == "call.dtmf" and frame.get("digits"):
                    await start_turn(
                        f"d{len(call.call_id)}{frame['digits']}", frame_call_dtmf(str(frame["digits"]))
                    )
        finally:
            self.active.pop(call.call_id, None)
            self.escalated.discard(call.call_id)
            if warming is not None and not warming.done():
                warming.cancel()
            if running is not None and not running.done():
                await self.adapter.interrupt(session_key)
                running.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await running
        if self.post_call_turn:
            await self._post_call(session_key, info, call.stop_reason)

    async def voice_turn(self, call: LiveCall, session_key: str, turn_id: str, prompt: str) -> None:
        """One streamed reply on a live call (used by the supervisor after a take-over)."""
        await self._voice_turn(call, session_key, turn_id, prompt)

    async def _voice_turn(
        self, call: LiveCall, session_key: str, turn_id: str, prompt: str, interrupted: set[str] | None = None
    ) -> None:
        cut_off = interrupted if interrupted is not None else set[str]()
        speech = SpeechFilter()
        marker = AddOwnerMarker()  # [[ADD_OWNER …]] in the reply: add the owner, never spoken
        sent = False
        filler_sent = False
        final = ""
        try:
            async for chunk in self.adapter.run_turn(
                session_key, prompt, kind=TurnKind.VOICE, resume_id=self.get_session(session_key)
            ):
                if isinstance(chunk, TextDelta):
                    spoken = speech.feed(marker.feed(chunk.text))
                    await self._maybe_escalate(call, marker)
                    if spoken.strip() or (sent and spoken):
                        await call.text(turn_id, spoken)
                        sent = True
                elif isinstance(chunk, ToolActivity):
                    if chunk.status == "started" and not sent and not filler_sent:
                        await call.filler()
                        filler_sent = True
                elif isinstance(chunk, TurnDone):
                    if chunk.session_id:
                        self.set_session(session_key, chunk.session_id)
                    final = chunk.text
                else:  # TurnError
                    if turn_id in cut_off:
                        return  # the caller interrupted this turn; its error is just the interruption
                    log.warning("voice turn error on %s: %s", call.call_id, chunk.message)
                    if not sent:
                        await call.say(SORRY, turn_id=turn_id)
                        return
            tail = speech.feed(marker.flush()) + speech.flush()
            if not sent and final and not is_no_reply(final):
                whole, mark = SpeechFilter(), AddOwnerMarker()
                text = mark.feed(final) + mark.flush()
                await self._maybe_escalate(call, mark)
                await call.say(whole.feed(text) + whole.flush(), turn_id=turn_id)
                return
            await call.text(turn_id, tail, done=True)
            self.turns_completed += 1
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("voice turn failed on %s", call.call_id)
            if not sent and turn_id not in cut_off:
                await call.say(SORRY, turn_id=turn_id)

    async def _maybe_escalate(self, call: LiveCall, marker: AddOwnerMarker) -> None:
        """The agent wrote [[ADD_OWNER …]]: ask the voice service to add the owner (once per call)."""
        if marker.found is None or call.call_id in self.escalated:
            return
        self.escalated.add(call.call_id)
        urgency, reason = marker.found
        escalate: Any = getattr(call, "escalate", None)
        try:
            if escalate is not None:
                await escalate(reason, urgency=urgency)
            else:  # promptli SDK before 0.2.4
                frame = {"type": "call.escalate", "reason": reason, "urgency": urgency}
                await call._send(frame)  # pyright: ignore[reportPrivateUsage]
            log.info("asked to add the owner to %s (%s)", call.call_id, urgency)
        except Exception:
            log.warning("could not send call.escalate on %s", call.call_id, exc_info=True)

    async def _post_call(self, session_key: str, info: dict[str, Any], reason: str | None) -> None:
        try:
            async for chunk in self.adapter.run_turn(
                session_key,
                frame_post_call(info, reason),
                kind=TurnKind.POST_CALL,
                resume_id=self.get_session(session_key),
            ):
                if isinstance(chunk, TurnDone) and chunk.session_id:
                    self.set_session(session_key, chunk.session_id)
        except Exception:
            log.exception("post-call turn failed for %s", info.get("call_id"))
