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
