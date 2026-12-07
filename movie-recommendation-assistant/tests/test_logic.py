"""Unit tests for the pure logic (no network, no Streamlit). Run: python -m unittest discover -s tests"""
import io
import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cards  # noqa: E402
import recommender as rec  # noqa: E402

CSV = Path(__file__).resolve().parent.parent / "data" / "movies.csv"


class CatalogueTests(unittest.TestCase):
    def setUp(self):
        self.df, self.notes = rec.load_catalogue(CSV)

    def test_sample_meets_brief(self):
        self.assertGreaterEqual(len(self.df), 150)
        self.assertEqual(self.notes, [])
        self.assertTrue(self.df["movie_id"].is_unique)
        self.assertTrue(self.df["rating"].between(0, 10).all())
        self.assertGreaterEqual(self.df["language"].nunique(), 3)

    def test_stats_use_pandas_values(self):
        s = rec.catalogue_stats(self.df)
        self.assertEqual(s["movies"], len(self.df))
        self.assertAlmostEqual(s["avg_rating"], round(self.df["rating"].mean(), 2))

    def test_bad_rows_are_dropped_with_note(self):
        raw = pd.read_csv(CSV, dtype=str, keep_default_na=False)
        raw.loc[0, "rating"] = "abc"
        df, notes = rec.validate_catalogue(raw)
        self.assertEqual(len(df), len(raw) - 1)
        self.assertEqual(len(notes), 1)

    def test_bom_header_is_accepted(self):
        text = "﻿" + CSV.read_text(encoding="utf-8")
        df, _ = rec.load_catalogue(io.StringIO(text))
        self.assertEqual(len(df), len(self.df))

    def test_wrong_and_empty_files_raise_clear_errors(self):
        with self.assertRaisesRegex(rec.CatalogueError, "Missing required column"):
            rec.validate_catalogue(pd.DataFrame({"x": [1]}))
        with self.assertRaisesRegex(rec.CatalogueError, "empty"):
            rec.load_catalogue(io.StringIO(""))


class LookupAndShortlistTests(unittest.TestCase):
    def setUp(self):
        self.df, _ = rec.load_catalogue(CSV)

    def test_exact_fuzzy_and_missing_titles(self):
        r = rec.find_titles(self.df, "kaithi, 3 idiot, Avatar 7")
        self.assertEqual(set(r.matched["title"]), {"Kaithi", "3 Idiots"})
        self.assertEqual(r.not_found, ["Avatar 7"])
        self.assertEqual(len(r.fuzzy), 1)

    def test_shortlist_excludes_ids_and_filters_language(self):
        fav = rec.find_titles(self.df, "Kaithi").matched
        sl = rec.build_shortlist(self.df, ["Thriller"], fav, ["Tamil"], set(fav["movie_id"]))
        self.assertNotIn("Kaithi", set(sl.df["title"]))
        self.assertTrue((sl.df["language"] == "Tamil").all())
        self.assertTrue((sl.df["mood_overlap"] + sl.df["fav_overlap"] >= 1).all())
        self.assertLessEqual(len(sl.df), rec.SHORTLIST_SIZE)

    def test_scores_sorted_descending(self):
        sl = rec.build_shortlist(self.df, ["Comedy", "Family"], self.df.iloc[0:0], [], set())
        self.assertEqual(list(sl.df["score"]), sorted(sl.df["score"], reverse=True))


class AIOutputTests(unittest.TestCase):
    def setUp(self):
        self.df, _ = rec.load_catalogue(CSV)
        self.sl = rec.build_shortlist(self.df, ["Comedy"], self.df.iloc[0:0], [], set()).df

    def test_parse_json_tolerates_fences_and_prose(self):
        self.assertEqual(rec.parse_json('```json\n{"a": 1}\n```'), {"a": 1})
        self.assertEqual(rec.parse_json('Here you go: {"a": 1} thanks'), {"a": 1})
        self.assertIsNone(rec.parse_json("no json here"))

    def test_outside_ids_are_dropped(self):
        good = self.sl.iloc[0]["movie_id"]
        data = {"recommendations": [
            {"movie_id": 99999, "reason": "outside", "why_you_may_like_it": ""},
            {"movie_id": good, "reason": "inside", "why_you_may_like_it": ""},
            {"movie_id": good, "reason": "duplicate", "why_you_may_like_it": ""},
        ]}
        recs, dropped = rec.validate_ranking(data, self.sl, 5)
        self.assertEqual([r.movie_id for r in recs], [good])
        self.assertEqual(dropped, 1)

    def test_bad_structure_raises(self):
        with self.assertRaises(rec.AIError):
            rec.validate_ranking({"foo": "bar"}, self.sl, 5)

    def test_long_reason_is_trimmed_to_one_line(self):
        good = self.sl.iloc[0]["movie_id"]
        data = [{"movie_id": good, "reason": "word " * 200 + "\nnewline", "why_you_may_like_it": ""}]
        recs, _ = rec.validate_ranking(data, self.sl, 5)
        self.assertNotIn("\n", recs[0].reason)
        self.assertLessEqual(len(recs[0].reason), 202)


class UnusualMoodAndCardTests(unittest.TestCase):
    def setUp(self):
        self.df, _ = rec.load_catalogue(CSV)

    def test_unknown_mood_without_ai_is_reported_not_guessed(self):
        r = rec.map_mood("wobbly", rec.all_genres(self.df), None)
        self.assertEqual((r.genres, r.source), ([], "unmapped"))

    def test_known_mood_without_ai_uses_keyword_rules(self):
        r = rec.map_mood("feel-good", rec.all_genres(self.df), None)
        self.assertEqual(r.source, "fallback")
        self.assertIn("Comedy", r.genres)

    def test_card_html_escapes_untrusted_text(self):
        r = rec.Recommendation("1", "<script>alert(1)</script>", 2020, 8.0, "English", ["Drama"], "<b>x</b>", "<i>y</i>")
        html = cards.card_html(r, 1)
        self.assertNotIn("<script>", html)
        self.assertNotIn("<b>x</b>", html)
        self.assertIn("&lt;script&gt;", html)


if __name__ == "__main__":
    unittest.main()
