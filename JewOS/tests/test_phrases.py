"""Offline tests for the JewOS Bibi phrase engine (no third-party deps)."""
from __future__ import annotations

import random
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "overlay/usr/share/jewos/lib"))

import jewos_phrases as jp  # noqa: E402


class PhraseBankTests(unittest.TestCase):
    def test_every_context_has_enough_phrases(self):
        for ctx, items in jp.PHRASES.items():
            self.assertGreaterEqual(len(items), 8, f"{ctx} has too few phrases")

    def test_no_empty_or_duplicate_texts_in_context(self):
        for ctx, items in jp.PHRASES.items():
            cleaned = [p.strip() for p in items]
            self.assertTrue(all(cleaned), f"empty phrase in {ctx}")
            self.assertEqual(len(cleaned), len(set(cleaned)), f"duplicate in {ctx}")

    def test_ids_unique(self):
        ids = [pid for pid, _ in jp.all_phrases()]
        self.assertEqual(len(ids), len(set(ids)))

    def test_contexts_sane(self):
        for ctx in ("idle", "welcome", "morning", "evening", "erev", "shabbat", "yomtov",
                    "remind", "kiosk", "strict", "motzei", "holiday"):
            self.assertIn(ctx, jp.PHRASES)


class PhraseEngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "bibi.json"

    def tearDown(self):
        self.tmp.cleanup()

    def engine(self, seed: int = 7) -> jp.PhraseEngine:
        return jp.PhraseEngine(self.path, random.Random(seed))

    def test_full_cycle_has_no_repeats_and_is_exhaustive(self):
        for ctx, items in jp.PHRASES.items():
            if self.path.exists():
                self.path.unlink()
            eng = self.engine(11)
            got = [eng.next(ctx) for _ in range(len(items))]
            self.assertEqual(len(set(got)), len(items), f"repeat inside first cycle of {ctx}")
            self.assertEqual(set(got), set(items), f"cycle of {ctx} not exhaustive")
            self.assertEqual(eng.remaining(ctx), 0)

    def test_many_cycles_never_repeat_adjacent(self):
        for ctx, items in jp.PHRASES.items():
            if self.path.exists():
                self.path.unlink()
            eng = self.engine(23)
            seq = [eng.next(ctx) for _ in range(len(items) * 6)]
            for a, b in zip(seq, seq[1:]):
                self.assertNotEqual(a, b, f"adjacent repeat in {ctx}: {a!r}")
            n = len(items)
            for start in range(0, len(seq) - n + 1, n):
                window = seq[start:start + n]
                self.assertEqual(len(set(window)), n, f"repeat inside cycle of {ctx}")

    def test_persistence_prevents_restart_repeat(self):
        items = jp.PHRASES["shabbat"]
        eng = self.engine(3)
        first_cycle = [eng.next("shabbat") for _ in range(len(items))]
        last = first_cycle[-1]
        # new process, same state file
        eng2 = self.engine(99)
        nxt = eng2.next("shabbat")
        self.assertNotEqual(nxt, last)
        self.assertIn(nxt, items)
        # the new bag must contain every phrase exactly once; none from the
        # previous cycle can reappear until the full bag is consumed
        rest = [nxt] + [eng2.next("shabbat") for _ in range(len(items) - 1)]
        self.assertEqual(len(set(rest)), len(items))

    def test_restart_mid_cycle_continues_without_repeat(self):
        items = jp.PHRASES["idle"]
        eng = self.engine(5)
        seen = [eng.next("idle") for _ in range(5)]
        rest = []
        for i in range(len(items) - 5):
            e = self.engine(100 + i)
            rest.append(e.next("idle"))
            seen.append(rest[-1])
        self.assertEqual(len(set(seen)), len(items), "restart reset the bag")
        # full new cycle after exhausted
        e = self.engine(500)
        tail = [e.next("idle") for _ in range(len(items))]
        self.assertEqual(len(set(tail)), len(items))
        self.assertNotEqual(tail[0], seen[-1])

    def test_contexts_are_independent(self):
        eng = self.engine(4)
        a_last = None
        for _ in range(len(jp.PHRASES["morning"])):
            a_last = eng.next("morning")
        # evening untouched
        self.assertEqual(eng.remaining("evening"), len(jp.PHRASES["evening"]))
        ev = eng.next("evening")
        self.assertIn(ev, jp.PHRASES["evening"])
        self.assertIsNotNone(a_last)

    def test_aliases_and_unknown_context(self):
        eng = self.engine(1)
        self.assertIn(eng.next("erev_shabbat"), jp.PHRASES["erev"])
        self.assertIn(eng.next("havdalah"), jp.PHRASES["motzei"])
        self.assertIn(eng.next("no_such_context"), jp.PHRASES["idle"])

    def test_corrupt_state_file_recovers(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("{ this is not json", encoding="utf-8")
        eng = self.engine(1)
        self.assertIn(eng.next("idle"), jp.PHRASES["idle"])

    def test_invalid_ids_in_state_are_ignored(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text('{"bags":{"idle":[999,-1,"x",0]},"last":{"idle":"idle:999"}}', encoding="utf-8")
        eng = self.engine(1)
        out = eng.next("idle")
        self.assertIn(out, jp.PHRASES["idle"])

    def test_reset(self):
        eng = self.engine(1)
        for _ in range(3):
            eng.next("kiosk")
        eng.reset("kiosk")
        self.assertEqual(eng.remaining("kiosk"), len(jp.PHRASES["kiosk"]))
        ids = [eng.next_phrase_id("kiosk")[0] for _ in range(len(jp.PHRASES["kiosk"]))]
        self.assertEqual(len(set(ids)), len(jp.PHRASES["kiosk"]))

    def test_all_seeds_no_adjacent_repeat(self):
        for seed in range(40):
            if self.path.exists():
                self.path.unlink()
            eng = self.engine(seed)
            prev = None
            for _ in range(60):
                p = eng.next("idle")
                self.assertNotEqual(p, prev, f"seed {seed} repeated {p!r}")
                prev = p


if __name__ == "__main__":
    unittest.main(verbosity=2)
