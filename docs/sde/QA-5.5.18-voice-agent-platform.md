<a id="topic-5-5-18"></a>
# 5.5.18 Tier 3 (AI/data): voice-agent platform

Alice calls Guide support and asks whether her import finished. The agent starts speaking, but Alice interrupts: “No, I meant the second import.” Old synthesized audio is still queued, and a late tool result arrives for the first question. A voice platform must coordinate what was recognized, what is being generated, what the caller actually heard, and which actions already became real.

## 5.5.18.1 Trace media and decisions separately

A voice platform combines media transport, session identity, turn management, model inference, tool execution, and observability. **Speech-to-text**, or STT, produces transcript candidates from audio; a language model reasons or composes; **text-to-speech**, or TTS, synthesizes playable audio. Some realtime models combine parts of that pipeline, but the session still needs clear turn and action boundaries.

**Voice activity detection**, VAD, estimates whether audio contains speech. It is not the same as deciding a person has finished their thought. **Endpointing** or turn detection decides when to respond using timing and possibly linguistic/contextual signals. An aggressive setting responds quickly but cuts off pauses; a conservative one waits awkwardly. Evaluate with the actual languages, noise, and conversational tasks.

```text
caller audio -> media gateway -> STT/turn decision
                                      |
                         context -> model -> bounded tools
                                      |
                         text/audio generation -> playback
caller interruption -----------------> cancel/drop old output
```

WebRTC is a protocol family for realtime media/data connectivity; telephony introduces another ingress/egress and signaling path. Codec, jitter buffering, network routing, and audio processing affect the conversation independently of model text quality. A browser text chatbot with TTS added at the end has not necessarily solved media-session recovery.

## 5.5.18.2 Spend latency where the caller perceives it

Measure end of useful user speech to first audible agent response, not merely provider API completion. Capture STT finalization, endpoint decision, model first useful output, tool latency, TTS first audio, and playback scheduling. These stages can overlap, so summing every standalone measurement can misrepresent the actual critical path.

As an illustrative sequential budget, 200 milliseconds of endpointing, 300 of model startup, and 150 of speech startup already total 650 milliseconds before network/playout overhead. Those are planning numbers, not measured LiveKit or provider results. Streaming and shorter spoken responses can help, while excessive context and unnecessary tool calls add work to each turn.

If 500 simultaneous calls each hold one media session, model demand depends on speaking/thinking duty cycles and turn frequency, not simply 500 text requests per second. Model, STT, TTS, media CPU, and telephony capacity need separate admission and cost models. A long silent connection can still consume session resources.

## 5.5.18.3 Give every response a turn generation

An **interruption**, sometimes called barge-in, is the caller speaking while the agent has pending or playing output. Cancel work where supported, clear stale queued audio, and prevent late chunks from re-entering playback. Cancellation alone is insufficient: providers may complete after cancellation or a callback may already be queued.

The model assigns each user turn a generation. Audio carries the generation that produced it. The partial serving guard is:

```python
if turn != self.turn:
    return False
```

Starting a new turn clears pending old audio and advances the current generation. A late old chunk fails the guard. Already played audio remains in `heard`; it cannot be unsaid. Conversation state should reflect what was actually presented rather than assuming the entire generated sentence was heard.

Partial STT hypotheses can change. Do not irreversibly act on “book” before the final utterance may become “do not book.” Even a final transcript is fallible; consequential actions can require explicit confirmation, read-back of critical details, and an authorized action service. Spoken caller identity is not automatically authenticated account identity.

## 5.5.18.4 Run the interruption boundary without pretending to test audio

The Python 3.13 session model below handles greeting output, current transcript finalization, queued chunks, and a synthetic confirmed action. It does not use a microphone, telephony account, LiveKit SDK, or hosted inference. The action map stands for a retained external intent boundary; an actual action needs durable identity and current authorization.

Runnable file: [voice_turns.py](code/5.5.18/voice_turns.py). From `docs/sde`, run `python code/5.5.18/voice_turns.py`. The complete file is reproduced below.

```python file=voice_turns.py
"""Transport-independent turn/playback model. No audio device or LiveKit SDK."""
from collections import deque


class Session:
    def __init__(self):
        self.turn = 0
        self.pending = deque()
        self.heard = []
        self.final_transcripts = {}
        self.actions = {}

    def start_user_turn(self):
        self.turn += 1
        self.pending.clear()
        return self.turn

    def transcript(self, turn, text, final=False):
        if turn != self.turn:
            return False
        if final:
            self.final_transcripts[turn] = text
        return True

    def offer_audio(self, turn, chunk):
        if turn != self.turn:
            return False
        self.pending.append((turn,chunk))
        return True

    def play_one(self):
        if not self.pending:
            return None
        turn, chunk = self.pending.popleft()
        if turn != self.turn:
            return None
        self.heard.append((turn,chunk))
        return chunk

    def commit_action(self, turn, key, action, confirmed=False):
        if turn != self.turn or turn not in self.final_transcripts or not confirmed:
            raise PermissionError('current finalized turn and explicit confirmation required')
        if key in self.actions and self.actions[key] != action:
            raise ValueError('action identity conflict')
        self.actions[key] = action
        return action


def main():
    session = Session()
    first = session.start_user_turn()
    session.offer_audio(first,'Hello, how can I help?')
    assert session.play_one() == 'Hello, how can I help?'
    second = session.start_user_turn()
    assert not session.offer_audio(first,'obsolete continuation')
    assert session.transcript(second,'Please help with my import',final=True)
    print('greeting and interruption-generation demonstration passed')


if __name__ == '__main__':
    main()
```


The separate focused tests remain runnable and are reproduced too. They check a basic greeting, interruption before queued output plays, stale late audio, refusal to act on a partial transcript, and the fact that interruption does not undo an already committed action.

Runnable file: [tests/test_turns.py](code/5.5.18/tests/test_turns.py). From `docs/sde`, run `python code/5.5.18/tests/test_turns.py`. The complete file is reproduced below.

```python file=tests/test_turns.py
"""Focused model tests; not speech recognition or LiveKit integration tests."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from voice_turns import Session


class TurnTests(unittest.TestCase):
    def test_greeting(self):
        session = Session(); turn = session.start_user_turn()
        self.assertTrue(session.offer_audio(turn,'Hello'))
        self.assertEqual(session.play_one(),'Hello')

    def test_interruption_drops_queued_and_late_audio(self):
        session = Session(); old = session.start_user_turn()
        session.offer_audio(old,'heard'); session.play_one()
        session.offer_audio(old,'queued')
        current = session.start_user_turn()
        self.assertFalse(session.offer_audio(old,'late'))
        self.assertIsNone(session.play_one())
        self.assertEqual(session.heard,[(old,'heard')])
        self.assertTrue(session.offer_audio(current,'new answer'))

    def test_partial_transcript_cannot_commit_action(self):
        session = Session(); turn = session.start_user_turn()
        session.transcript(turn,'book',final=False)
        with self.assertRaises(PermissionError):
            session.commit_action(turn,'k1','book appointment',confirmed=True)

    def test_action_survives_interruption_and_replay_is_stable(self):
        session = Session(); turn = session.start_user_turn()
        session.transcript(turn,'book appointment',final=True)
        session.commit_action(turn,'k1','book appointment',confirmed=True)
        session.commit_action(turn,'k1','book appointment',confirmed=True)
        session.start_user_turn()
        self.assertEqual(session.actions,{'k1':'book appointment'})
        with self.assertRaises(PermissionError):
            session.commit_action(turn,'k2','another action',confirmed=True)


if __name__ == '__main__':
    unittest.main()
```


Both files were executed with CPython 3.13.11; the four unittest cases passed. These are deterministic control-state tests, not recognition accuracy, natural conversation quality, realtime latency, or LiveKit integration tests. The synthetic action's confirmation flag represents a trusted controller decision, not permission for an untrusted model argument to self-authorize.

## 5.5.18.5 Design session recovery and handoffs explicitly

A media reconnect may resume the same logical conversation while the underlying transport/session instance changes. Retain authorized conversation identity, useful transcript state, confirmed action identities, and handoff status. Ephemeral audio buffers can be discarded under a defined recovery policy. Never restart an external booking merely because a new media session was created.

A human or specialist handoff needs a concise authorized summary and the actual state of pending actions. Transferring every raw transcript indiscriminately increases context, privacy exposure, and ambiguity. The new handler should know whether an action was proposed, accepted, unknown, or completed. Silence during a slow tool can be acknowledged honestly without claiming the tool succeeded.

LiveKit's official documentation describes agent pipelines, turn detection, interruption handling, and playback concepts. It is used here as a documented reference platform, not a deployment claim. No SDK API is copied from memory; a future SDK implementation should pin its version and run provider-backed behavioral and media tests under the selected environment.

## 5.5.18.6 Test conversations as well as control code

Record a permitted evaluation set of greetings, corrections, names/numbers, interruptions, silence, background noise, accents/languages, and tool failures. Separate recognition errors, turn-boundary errors, wrong tool selection, unsupported spoken claims, and action duplication. A model that passes a text transcript test can still fail after STT changes a critical word.

Measure audible interruption delay and the fraction of stale output played after barge-in. Test disconnect during a pending payment or booking and verify recovery queries rather than repeats the side effect. Monitor quality and cost by conversation outcome, not only average call duration.

Recording, transcript retention, and tenant access need explicit product policies and verified deployment settings. Restrict tool capabilities and external destinations; an audio-delivered prompt injection is still untrusted input. Never let a synthesized “confirmed” sound substitute for the authoritative action receipt.

## 5.5.18.7 Try cancelling the action by clearing audio

The agent books an appointment, then Alice interrupts its spoken confirmation. Does dropping the confirmation audio undo the booking?

No. The action is already committed. Retain its identity, explain the outcome on the new turn, and use a separate authorized cancellation workflow if requested. Media cancellation and business compensation are different operations.

For another exercise, allow all late TTS chunks to enqueue after an interruption. The old answer can speak over the corrected one despite the model task being cancelled. Check the turn generation at every output publication path, including callbacks that complete after cancellation.

A voice agent must know which turn it is answering and which parts of that answer the caller actually heard. Keeping media generations separate from durable action identities makes interruption natural without making completed business effects disappear.

## Sources

- [LiveKit Agents introduction](https://docs.livekit.io/agents/) — Official reference architecture for media-connected voice agents; no SDK deployment executed.
- [LiveKit turn detection and interruptions](https://docs.livekit.io/agents/logic/turns/) — Documented turn/interruption concepts; no fixed defaults or API signatures assumed.
- [LiveKit speech and audio](https://docs.livekit.io/agents/multimodality/audio/) — Speech generation/playback concepts and lifecycle.
- [RFC 8825: WebRTC overview](https://www.rfc-editor.org/rfc/rfc8825.html) — Realtime communication protocol-suite context; January 2021.

Verified on: 2026-12-15
