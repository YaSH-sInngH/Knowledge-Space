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
