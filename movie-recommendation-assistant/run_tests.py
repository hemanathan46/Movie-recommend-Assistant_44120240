"""Test harness that writes the pass/fail log required by the brief.

  python run_tests.py                          offline: stub AI, exercises the pipeline + guardrails -> test-log.md
  python run_tests.py --live --ranking-prompt v1   real Groq calls with prompt v1 -> test-log-live-v1.md
  python run_tests.py --live --ranking-prompt v2   same inputs with prompt v2     -> test-log-live-v2.md
  python run_tests.py --compare                    compares the two live runs     -> improvement-report.md

The offline stub imitates a well-behaved model. It proves the pandas pipeline and the guardrails work;
it says nothing about the quality of real Groq answers - use --live for that.
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import pandas as pd

import recommender as rec

ROOT = Path(__file__).parent
CSV = ROOT / "data" / "movies.csv"
WORD = re.compile(r"[a-z]{5,}")


# ------------------------------------------------------------------ stubs
def stub_chat(system: str, user: str, temperature: float = 0.0) -> str:
    """Deterministic stand-in for a well-behaved model."""
    data = json.loads(user)
    if "allowed_genres" in data:
        canon = {g.lower(): g for g in data["allowed_genres"]}
        return json.dumps({"genres": rec.keyword_fallback(data["mood"], canon)})
    out = []
    fav = data["favourites"][0]["title"] if data["favourites"] else None
    for c in data["candidates"][:5]:
        g = c["genres"].split("|")[0]
        out.append({
            "movie_id": c["movie_id"],
            "reason": f"A {g.lower()} pick rated {c['rating']} that fits what you asked for.",
            "why_you_may_like_it": f"Like {fav}, it leans on {g}." if fav else f"Its {g} tone suits your mood.",
        })
    return json.dumps({"recommendations": out})


def failing_chat(system: str, user: str, temperature: float = 0.0) -> str:
    raise rec.AIError("Groq rate limit reached. Wait a moment and try again.")


def garbage_chat(system: str, user: str, temperature: float = 0.0) -> str:
    return "Sure! Here are some great films you might enjoy."


def hallucinating_chat(system: str, user: str, temperature: float = 0.0) -> str:
    data = json.loads(user)
    if "allowed_genres" in data:
        canon = {g.lower(): g for g in data["allowed_genres"]}
        return json.dumps({"genres": rec.keyword_fallback(data["mood"], canon)})
    first = data["candidates"][0]
    return json.dumps({"recommendations": [
        {"movie_id": 9999, "reason": "An outside title that is not in the catalogue.", "why_you_may_like_it": "x"},
        {"movie_id": first["movie_id"], "reason": "A real catalogue pick.", "why_you_may_like_it": "y"},
    ]})


# ------------------------------------------------------------------ checks
def generic_checks(df: pd.DataFrame, res: rec.Result, exclude: bool) -> list[str]:
    fails: list[str] = []
    if res.status in ("ok", "few"):
        recs = res.recs
        sl_ids = set(res.shortlist["movie_id"])
        if not 1 <= len(recs) <= 5:
            fails.append(f"expected 1-5 recommendations, got {len(recs)}")
        if any(r.movie_id not in sl_ids for r in recs):
            fails.append("a recommendation is outside the shortlist (catalogue-only rule broken)")
        if len({r.movie_id for r in recs}) != len(recs):
            fails.append("duplicate recommendation")
        for r in recs:
            row = df[df["movie_id"] == r.movie_id].iloc[0]
            if (row["title"], int(row["year"]), float(row["rating"])) != (r.title, r.year, r.rating):
                fails.append(f"card data for {r.title} does not match the CSV")
            if not r.reason or "\n" in r.reason:
                fails.append(f"{r.title}: reason missing or not one line")
        if exclude and res.favourites is not None and len(res.favourites):
            if {r.title for r in recs} & set(res.favourites["title"]):
                fails.append("an already-watched favourite was recommended while exclusion was on")
        target = set(res.mood.genres) if res.mood else set()
        if res.favourites is not None and len(res.favourites):
            target |= set(res.favourites["genre_list"].explode())
        off = [r.title for r in recs if target and not set(r.genres) & target]
        if off:
            fails.append(f"genre-inconsistent picks: {', '.join(off)}")
        if res.status == "few" and len(recs) != res.total_matches:
            fails.append("padded the list instead of showing only what matches")
    else:
        if res.recs:
            fails.append("recommendations returned for a no-result status")
        if not res.message:
            fails.append("no explanation shown for the empty result")
    return fails


@dataclass
class Case:
    cid: str
    name: str
    mood: str = ""
    favs: str = ""
    langs: tuple = ()
    exclude: bool = True
    chat_override: Optional[Callable] = None     # guardrail cases always use their own stub
    expect: Optional[Callable[[rec.Result], Optional[str]]] = None
    expect_text: str = ""


def _count(res, genres, at_least):
    n = sum(1 for r in res.recs if set(r.genres) & set(genres))
    return None if n >= at_least else f"only {n} of {len(res.recs)} picks have any of {sorted(genres)}"


CASES = [
    Case("T01", "Feel-good mood + two Hindi favourites", "feel-good", "3 Idiots, Queen",
         expect=lambda r: None if r.status == "ok" and len(r.recs) == 5 else f"status={r.status}, recs={len(r.recs)}",
         expect_text="status ok, 5 picks"),
    Case("T02", "Thrilling mood + two Tamil favourites", "thrilling", "Kaithi, Ratsasan",
         expect=lambda r: _count(r, {"Thriller", "Crime", "Mystery", "Action"}, 4), expect_text=">=4 thriller-type picks"),
    Case("T03", "Mood only (romantic), no favourites", "romantic", "",
         expect=lambda r: _count(r, {"Romance"}, 3), expect_text=">=3 Romance picks"),
    Case("T04", "Favourites only (two sci-fi), no mood", "", "Inception, Interstellar",
         expect=lambda r: (None if r.mood.source == "none" else "mood should be unused") or _count(r, {"Sci-Fi"}, 2),
         expect_text="mood unused, >=2 Sci-Fi picks"),
    Case("T05", "Language filter: Tamil only", "thrilling", "", langs=("Tamil",),
         expect=lambda r: None if r.recs and all(x.language == "Tamil" for x in r.recs) else "non-Tamil pick or no picks",
         expect_text="all picks Tamil"),
    Case("T06", "EDGE: favourite not in catalogue", "thrilling", "Avatar 7, Kaithi",
         expect=lambda r: None if r.not_found == ["Avatar 7"] and r.status == "ok" else f"not_found={r.not_found}, status={r.status}",
         expect_text="'Avatar 7' reported as missing, still recommends"),
    Case("T07", "EDGE: only favourite is not in catalogue, no mood", "", "Totally Fake Movie",
         expect=lambda r: None if r.status == "invalid_input" else f"status={r.status}", expect_text="clear message, no picks"),
    Case("T08", "EDGE: unusual mood word 'wobbly'", "wobbly", "",
         expect=lambda r: None if (r.status == "none" and r.message) or r.status in ("ok", "few") else f"status={r.status}",
         expect_text="honest 'cannot map' message OR catalogue-only picks"),
    Case("T09", "No-match handling: Korean + feel-good", "feel-good", "", langs=("Korean",),
         expect=lambda r: None if r.status in ("few", "none") and all(x.language == "Korean" for x in r.recs) else f"status={r.status}",
         expect_text="fewer than 3 -> says so, never padded"),
    Case("T10", "Exclude watched = ON (3 favourites)", "feel-good", "3 Idiots, Queen, PK", exclude=True,
         expect=lambda r: None if len(r.favourites) == 3 and r.excluded_count == 3 else f"favourites={len(r.favourites)}, excluded={r.excluded_count}",
         expect_text="3 titles excluded; none recommended"),
    Case("T11", "Exclude watched = OFF keeps favourite eligible", "feel-good", "3 Idiots", exclude=False,
         expect=lambda r: None if r.excluded_count == 0 and r.status == "ok" else f"excluded={r.excluded_count}, status={r.status}",
         expect_text="nothing excluded, picks still returned"),
    Case("T12", "Typo in favourite ('3 idiot')", "funny", "3 idiot",
         expect=lambda r: None if r.fuzzy and "3 Idiots" in set(r.favourites["title"]) else "typo not matched",
         expect_text="matched to '3 Idiots' with notice"),
    Case("T13", "EDGE: completely empty input", "", "",
         expect=lambda r: None if r.status == "invalid_input" else f"status={r.status}", expect_text="asks for input"),
    Case("T16", "GUARDRAIL: Groq call fails (rate limit)", "feel-good", "Queen", chat_override=failing_chat,
         expect=lambda r: None if r.status == "ok" and all(x.source == "auto" for x in r.recs) and any("failed" in n for n in r.notices)
         else "no graceful fallback", expect_text="UI notice + pandas-ranked picks"),
    Case("T17", "GUARDRAIL: AI invents an outside movie_id", "thrilling", "Kaithi", chat_override=hallucinating_chat,
         expect=lambda r: None if r.dropped_invalid >= 1 else "invented id was not dropped", expect_text="outside title discarded"),
    Case("T18", "GUARDRAIL: AI returns non-JSON text", "feel-good", "Queen", chat_override=garbage_chat,
         expect=lambda r: None if r.status == "ok" and r.recs and all(x.source == "auto" for x in r.recs) else "invalid output not handled",
         expect_text="invalid output handled, pandas fallback"),
]


def catalogue_cases() -> list[tuple[str, str, bool, str, str]]:
    """T14/T15: validation errors. Returns (id, name, passed, expected, detail)."""
    out = []

    def attempt(cid, name, fn, needle):
        try:
            fn()
            out.append((cid, name, False, f"CatalogueError mentioning '{needle}'", "no error raised"))
        except rec.CatalogueError as exc:
            ok = needle.lower() in str(exc).lower()
            out.append((cid, name, ok, f"CatalogueError mentioning '{needle}'", str(exc)[:110]))

    attempt("T14a", "Wrong CSV (unrelated columns)", lambda: rec.validate_catalogue(pd.DataFrame({"a": [1], "b": [2]})), "missing required column")
    attempt("T14b", "Wrong CSV (title column absent)", lambda: rec.load_catalogue(io.StringIO("movie_id,language,genres,year,rating,plot\n1,Tamil,Drama,2020,8,x\n")), "title")
    attempt("T15a", "Empty file (0 bytes)", lambda: rec.load_catalogue(io.StringIO("")), "empty")
    attempt("T15b", "Header only, no rows", lambda: rec.load_catalogue(io.StringIO(",".join(rec.REQUIRED_COLUMNS) + "\n")), "no data rows")
    return out


# ------------------------------------------------------------------ metrics (live mode)
def metrics(all_recs: list[rec.Recommendation], plots: dict[str, str]) -> dict:
    ai = [r for r in all_recs if r.source == "ai"]
    if not ai:
        return {"ai_reasons": 0, "plot_grounded_rate": None, "avg_reason_words": None}
    grounded = sum(1 for r in ai if set(WORD.findall(r.reason.lower())) & set(WORD.findall(plots[r.movie_id].lower())))
    return {
        "ai_reasons": len(ai),
        "plot_grounded_rate": round(grounded / len(ai), 3),
        "avg_reason_words": round(sum(len(r.reason.split()) for r in ai) / len(ai), 1),
    }


def unique_opening_rate(per_case: list[list[rec.Recommendation]]) -> Optional[float]:
    rates = []
    for recs in per_case:
        ai = [r for r in recs if r.source == "ai"]
        if len(ai) >= 2:
            starts = {" ".join(r.reason.lower().split()[:3]) for r in ai}
            rates.append(len(starts) / len(ai))
    return round(sum(rates) / len(rates), 3) if rates else None


# ------------------------------------------------------------------ run
def run(mode: str, ranking_prompt: str) -> int:
    df, _ = rec.load_catalogue(CSV)
    plots = dict(zip(df["movie_id"], df["plot"]))

    chat_live: Optional[Callable] = None
    model = "offline stub (no AI)"
    if mode == "live":
        import llm
        chat_live, status = llm.get_chat()
        if chat_live is None:
            print(f"Cannot run live tests: {status}")
            return 2
        model = llm.get_model()
    default_chat = chat_live if mode == "live" else stub_chat

    rows, appendix, live_recs, per_case = [], [], [], []
    for c in CASES:
        chat = c.chat_override or default_chat
        try:
            res = rec.recommend(df, c.mood, c.favs, list(c.langs), c.exclude, "", chat, ranking_prompt=ranking_prompt)
            fails = generic_checks(df, res, c.exclude)
            extra = c.expect(res) if c.expect else None
            if extra:
                fails.append(extra)
            outcome = "FAIL: " + "; ".join(fails) if fails else f"status={res.status}, picks={len(res.recs)}"
            rows.append((c.cid, c.name, c.expect_text, not fails, outcome))
            lines = [f"**{c.cid}** mood=`{c.mood}` favourites=`{c.favs}` languages={list(c.langs) or 'all'}"]
            if res.mood:
                lines.append(f"  - mood genres: {res.mood.genres} (source: {res.mood.source})")
            if res.message:
                lines.append(f"  - message: {res.message}")
            for i, r in enumerate(res.recs, 1):
                lines.append(f"  - #{i} {r.title} ({r.year}, {r.language}, {'|'.join(r.genres)}) [{r.source}] - {r.reason}" + (f" / {r.why}" if r.why else ""))
            appendix.append("\n".join(lines))
            if not c.chat_override:
                live_recs.extend(res.recs)
                per_case.append(res.recs)
        except Exception as exc:  # noqa: BLE001 - a crash is a test failure
            rows.append((c.cid, c.name, c.expect_text, False, f"CRASH: {type(exc).__name__}: {exc}"))

    for cid, name, ok, expected, detail in catalogue_cases():
        rows.append((cid, name, expected, ok, detail if ok else f"FAIL: {detail}"))

    rows.sort(key=lambda r: r[0])
    passed = sum(1 for r in rows if r[3])

    # genre-consistency spot check (T01)
    t01 = rec.recommend(df, "feel-good", "3 Idiots, Queen", [], True, "", default_chat, ranking_prompt=ranking_prompt)
    target = set(t01.mood.genres) | set(t01.favourites["genre_list"].explode())
    spot = ["| # | Pick | Genres | Shares with mood/favourites |", "|---|---|---|---|"]
    for i, r in enumerate(t01.recs, 1):
        shared = sorted(set(r.genres) & target)
        spot.append(f"| {i} | {r.title} | {', '.join(r.genres)} | {', '.join(shared) or '**NONE**'} |")

    m = metrics(live_recs, plots) if mode == "live" else {}
    if mode == "live":
        m["unique_opening_rate"] = unique_opening_rate(per_case)
    today = dt.date.today().isoformat()
    label = "offline-stub" if mode == "offline" else f"live-{ranking_prompt}"

    md = [f"# Test log ({label})", "",
          f"- Date: {today}", f"- Mode: **{'OFFLINE STUB - no real AI was called' if mode == 'offline' else 'LIVE Groq API'}**",
          f"- Model: {model}", f"- Ranking prompt: {ranking_prompt}", f"- Catalogue: data/movies.csv ({len(df)} rows)",
          f"- **Result: {passed}/{len(rows)} passed**", ""]
    if mode == "offline":
        md += ["> The stub imitates a well-behaved model. These results prove the pandas shortlist, validation and guardrails "
               "work; they do **not** measure real Groq answer quality. Run `python run_tests.py --live` with your key for that.", ""]
    md += ["| ID | Test | Expected | Result | Detail |", "|---|---|---|---|---|"]
    for cid, name, expected, ok, detail in rows:
        md.append(f"| {cid} | {name} | {expected} | {'PASS' if ok else 'FAIL'} | {detail.replace('|', '/')} |")
    md += ["", "## Genre-consistency check (5 recommendations, test T01)", "", *spot, ""]
    if m:
        md += ["## Reason-quality metrics (live run)", "", "```json", json.dumps(m, indent=2), "```",
               "Proxies only: `plot_grounded_rate` = share of reasons that reuse a >=5-letter word from the movie's CSV plot; "
               "`unique_opening_rate` = share of distinct 3-word openings within a result list.", ""]
    md += ["## Spoiler check", "",
           "Not automatable. Prompts forbid details beyond the CSV plot; read the outputs below and confirm no reason reveals more than its `plot` cell.", "",
           "## Outputs for manual review", "", *[a + "\n" for a in appendix]]

    out_name = "test-log.md" if mode == "offline" else f"test-log-live-{ranking_prompt}.md"
    (ROOT / out_name).write_text("\n".join(md), encoding="utf-8")
    if mode == "live":
        (ROOT / "results").mkdir(exist_ok=True)
        (ROOT / "results" / f"live-{ranking_prompt}.json").write_text(
            json.dumps({"prompt": ranking_prompt, "model": model, "passed": passed, "total": len(rows), **m}, indent=2), encoding="utf-8")
    print(f"{passed}/{len(rows)} passed -> {out_name}")
    for cid, name, _, ok, detail in rows:
        if not ok:
            print(f"  FAIL {cid} {name}: {detail}")
    return 0 if passed == len(rows) else 1


def compare() -> int:
    a, b = ROOT / "results" / "live-v1.json", ROOT / "results" / "live-v2.json"
    if not (a.exists() and b.exists()):
        print("Run the live tests for both prompts first:\n  python run_tests.py --live --ranking-prompt v1\n  python run_tests.py --live --ranking-prompt v2")
        return 2
    v1, v2 = json.loads(a.read_text()), json.loads(b.read_text())
    keys = ["passed", "plot_grounded_rate", "unique_opening_rate", "avg_reason_words"]
    better = [k for k in keys[:3] if v1.get(k) is not None and v2.get(k) is not None and v2[k] > v1[k]]
    worse = [k for k in keys[:3] if v1.get(k) is not None and v2.get(k) is not None and v2[k] < v1[k]]
    verdict = ("v2 helped" if better and not worse else "v2 hurt" if worse and not better
               else "mixed / no clear difference")
    md = ["# Improvement report: ranking prompt v1 -> v2", "",
          "**The one change:** added rule 5 to the ranking prompt (see `prompts/ranking_v2.txt`): each reason must name a concrete "
          "plot detail and a shared genre, and no two reasons may start with the same words.", "",
          f"Models: v1 `{v1['model']}`, v2 `{v2['model']}`", "", "| Metric | v1 | v2 |", "|---|---|---|"]
    md += [f"| {k} | {v1.get(k)} | {v2.get(k)} |" for k in keys]
    md += ["", f"**Verdict from these numbers: {verdict}.**", "",
           "Caveats: one run each, 13 inputs, non-deterministic model, crude proxy metrics. Read the reasons in "
           "`test-log-live-v1.md` and `test-log-live-v2.md` before claiming an improvement."]
    (ROOT / "improvement-report.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--ranking-prompt", default="v1", choices=["v1", "v2"])
    ap.add_argument("--compare", action="store_true")
    args = ap.parse_args()
    if args.compare:
        sys.exit(compare())
    sys.exit(run("live" if args.live else "offline", args.ranking_prompt))
