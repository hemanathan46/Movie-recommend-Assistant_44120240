"""Core logic for the Movie Recommendation Assistant (no Streamlit / Groq imports).

Design rules (from the AI-09 brief):
  * Every count, filter, average and ranking score is computed with pandas.
  * The LLM only (a) maps a mood to catalogue genres and (b) explains / orders
    movies from a pandas-built shortlist. It never sees the whole CSV.
  * LLM output is validated: any movie_id that is not in the shortlist is
    dropped, so no outside titles can ever reach the UI.
"""
from __future__ import annotations

import difflib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import pandas as pd

REQUIRED_COLUMNS = ["movie_id", "title", "language", "genres", "year", "rating", "plot"]
PROMPT_DIR = Path(__file__).parent / "prompts"
SHORTLIST_SIZE = 15   # max rows sent to the LLM
TOP_N = 5             # recommendations shown
MIN_RESULTS = 3       # below this we say so instead of padding

# (system_prompt, user_message, temperature) -> raw model text
ChatFn = Callable[[str, str, float], str]


class CatalogueError(ValueError):
    """The uploaded CSV is empty, unreadable or has the wrong columns."""


class AIError(Exception):
    """The LLM call failed or returned unusable output (message is user-facing)."""


# --------------------------------------------------------------------------- #
# Catalogue loading & validation
# --------------------------------------------------------------------------- #
def _split_genres(value: str) -> list[str]:
    return [g.strip() for g in str(value).split("|") if g.strip()]


def validate_catalogue(raw: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Validate and clean a catalogue. Returns (clean_df, notes)."""
    if raw is None or raw.empty:
        raise CatalogueError("The file has no data rows. Please upload a catalogue with movies in it.")

    df = raw.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise CatalogueError(
            "This does not look like a movie catalogue. Missing required column(s): "
            f"{', '.join(missing)}. Expected columns: {', '.join(REQUIRED_COLUMNS)}. "
            f"Found: {', '.join(map(str, df.columns))}."
        )

    df = df[REQUIRED_COLUMNS].copy()
    for col in ["movie_id", "title", "language", "genres", "plot"]:
        df[col] = df[col].astype(str).str.strip()
    df["year"] = pd.to_numeric(df["year"], errors="coerce")
    df["rating"] = pd.to_numeric(df["rating"], errors="coerce")

    notes: list[str] = []
    bad = (
        df["year"].isna()
        | df["rating"].isna()
        | ~df["rating"].between(0, 10)
        | (df["title"] == "")
        | (df["genres"] == "")
        | (df["movie_id"] == "")
    )
    if bad.any():
        notes.append(f"Ignored {int(bad.sum())} row(s) with a missing or invalid title, genres, year or rating.")
        df = df[~bad]

    dup = df.duplicated("movie_id")
    if dup.any():
        notes.append(f"Ignored {int(dup.sum())} row(s) with a duplicate movie_id.")
        df = df[~dup]

    if df.empty:
        raise CatalogueError("No usable rows were found after validation. Check the year, rating and genres columns.")

    df["year"] = df["year"].astype(int)
    df["genre_list"] = df["genres"].apply(_split_genres)
    df["title_key"] = df["title"].str.lower()
    return df.reset_index(drop=True), notes


def load_catalogue(source) -> tuple[pd.DataFrame, list[str]]:
    """Read a CSV (path or file-like object) and validate it."""
    try:
        raw = pd.read_csv(source, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except pd.errors.EmptyDataError:
        raise CatalogueError("The file is empty. Please upload a CSV that contains a header row and movies.") from None
    except (pd.errors.ParserError, UnicodeDecodeError) as exc:
        raise CatalogueError(f"The file could not be read as a CSV: {exc}") from None
    return validate_catalogue(raw)


def catalogue_stats(df: pd.DataFrame) -> dict:
    """Counts / averages shown in the UI - all computed with pandas."""
    return {
        "movies": int(len(df)),
        "languages": int(df["language"].nunique()),
        "avg_rating": round(float(df["rating"].mean()), 2),
        "year_min": int(df["year"].min()),
        "year_max": int(df["year"].max()),
    }


def all_genres(df: pd.DataFrame) -> list[str]:
    return sorted(df["genre_list"].explode().dropna().unique().tolist())


# --------------------------------------------------------------------------- #
# Prompts & JSON helpers
# --------------------------------------------------------------------------- #
def load_prompt(name: str, version: str) -> str:
    path = PROMPT_DIR / f"{name}_{version}.txt"
    try:
        return path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        raise AIError(f"Prompt file not found: prompts/{path.name}") from None


def parse_json(text: Optional[str]):
    """Parse model output as JSON; tolerate code fences and stray text."""
    if not text:
        return None
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        pass
    m = re.search(r"\{.*\}", s, re.S)
    if m:
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            return None
    return None


def call_json(chat: ChatFn, system: str, user: str, temperature: float, attempts: int = 2):
    """Call the LLM and return parsed JSON. Retries once on invalid JSON."""
    for _ in range(attempts):
        data = parse_json(chat(system, user, temperature))
        if data is not None:
            return data
    raise AIError("The AI returned output that was not valid JSON (tried twice).")


def _clean(text, limit: int) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(s) <= limit:
        return s
    return s[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…"


# --------------------------------------------------------------------------- #
# Favourites lookup
# --------------------------------------------------------------------------- #
def split_titles(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"[,\n;]+", text or "") if p.strip()]


@dataclass
class TitleLookup:
    matched: pd.DataFrame
    not_found: list[str] = field(default_factory=list)
    fuzzy: list[str] = field(default_factory=list)


def find_titles(df: pd.DataFrame, text: str, cutoff: float = 0.8) -> TitleLookup:
    """Match typed titles to catalogue rows (exact, then close spelling)."""
    keys = df["title_key"].tolist()
    idx: list[int] = []
    not_found: list[str] = []
    fuzzy: list[str] = []
    for raw in split_titles(text):
        key = raw.lower()
        hit = df.index[df["title_key"] == key].tolist()
        if not hit:
            close = difflib.get_close_matches(key, keys, n=1, cutoff=cutoff)
            if close:
                hit = df.index[df["title_key"] == close[0]].tolist()
                fuzzy.append(f"“{raw}” → “{df.loc[hit[0], 'title']}”")
        if hit:
            idx.extend(hit)
        else:
            not_found.append(raw)
    matched = df.loc[list(dict.fromkeys(idx))] if idx else df.iloc[0:0]
    return TitleLookup(matched, not_found, fuzzy)


# --------------------------------------------------------------------------- #
# Mood -> genres
# --------------------------------------------------------------------------- #
MOOD_KEYWORDS: dict[str, list[str]] = {
    "feel-good": ["Comedy", "Family", "Romance", "Musical", "Animation"],
    "feel good": ["Comedy", "Family", "Romance", "Musical", "Animation"],
    "happy": ["Comedy", "Family", "Romance", "Musical", "Animation"],
    "cheerful": ["Comedy", "Family", "Musical"],
    "uplifting": ["Comedy", "Family", "Drama", "Musical"],
    "wholesome": ["Family", "Animation", "Comedy"],
    "light": ["Comedy", "Family", "Romance"],
    "fun": ["Comedy", "Adventure", "Family"],
    "funny": ["Comedy"],
    "thrilling": ["Thriller", "Action", "Crime", "Mystery"],
    "thriller": ["Thriller", "Crime", "Mystery"],
    "tense": ["Thriller", "Crime", "Mystery"],
    "suspenseful": ["Thriller", "Mystery", "Crime"],
    "gripping": ["Thriller", "Crime", "Drama"],
    "exciting": ["Action", "Adventure", "Thriller"],
    "action-packed": ["Action", "Adventure", "Thriller"],
    "adrenaline": ["Action", "Thriller", "Adventure"],
    "romantic": ["Romance", "Drama", "Musical"],
    "love": ["Romance", "Drama"],
    "scary": ["Horror", "Thriller", "Mystery"],
    "spooky": ["Horror", "Mystery", "Thriller"],
    "creepy": ["Horror", "Thriller", "Mystery"],
    "sad": ["Drama", "Romance", "Biography"],
    "emotional": ["Drama", "Romance", "Biography"],
    "heartfelt": ["Drama", "Family", "Romance"],
    "inspiring": ["Biography", "Sports", "Drama"],
    "motivational": ["Sports", "Biography", "Drama"],
    "adventurous": ["Adventure", "Action", "Fantasy"],
    "mind-bending": ["Sci-Fi", "Mystery", "Thriller"],
    "thought-provoking": ["Sci-Fi", "Drama", "Mystery"],
    "family": ["Family", "Animation", "Comedy"],
}


def keyword_fallback(mood: str, canon: dict[str, str]) -> list[str]:
    """Rule-based mood mapping used when the AI is unavailable or gives nothing."""
    m = mood.lower()
    found: list[str] = []
    for kw, genres in MOOD_KEYWORDS.items():
        if re.search(rf"(?<![\w-]){re.escape(kw)}(?![\w-])", m):
            found.extend(g for g in genres if g.lower() in canon)
    return list(dict.fromkeys(canon[g.lower()] for g in found))[:4]


@dataclass
class MoodResult:
    genres: list[str]
    source: str   # "ai" | "fallback" | "unmapped" | "none"
    note: str = ""


def map_mood(mood: str, available: list[str], chat: Optional[ChatFn], version: str = "v1") -> MoodResult:
    mood = (mood or "").strip()
    if not mood:
        return MoodResult([], "none")
    canon = {g.lower(): g for g in available}

    def fallback(prefix: str) -> MoodResult:
        genres = keyword_fallback(mood, canon)
        if genres:
            return MoodResult(genres, "fallback", prefix + " Used keyword rules instead.")
        return MoodResult([], "unmapped", f"{prefix} “{mood}” did not match any mood I know, so it was not used.".strip())

    if chat is None:
        return fallback("AI is unavailable.")
    try:
        system = load_prompt("mood_mapping", version)
        user = json.dumps({"mood": mood, "allowed_genres": available}, ensure_ascii=False)
        data = call_json(chat, system, user, 0.0)
        raw = data.get("genres") if isinstance(data, dict) else None
        if not isinstance(raw, list):
            raise AIError("The AI's mood mapping had an unexpected structure.")
        genres = list(dict.fromkeys(canon[g.lower()] for g in raw if isinstance(g, str) and g.lower() in canon))[:4]
        if genres:
            return MoodResult(genres, "ai")
        return fallback(f"The AI could not map “{mood}” to catalogue genres.")
    except AIError as exc:
        return fallback(f"Mood mapping by the AI failed ({exc}).")


# --------------------------------------------------------------------------- #
# Shortlisting (pandas only)
# --------------------------------------------------------------------------- #
@dataclass
class Shortlist:
    df: pd.DataFrame
    total_matches: int


def build_shortlist(
    df: pd.DataFrame,
    mood_genres: list[str],
    fav_df: pd.DataFrame,
    languages: list[str],
    exclude_ids: set[str],
    limit: int = SHORTLIST_SIZE,
) -> Shortlist:
    """Score every movie by genre overlap (mood counts double) plus a language bonus."""
    mood = set(mood_genres)
    fav_genres = set(fav_df["genre_list"].explode().dropna()) if len(fav_df) else set()
    fav_langs = set(fav_df["language"]) if len(fav_df) else set()

    cand = df
    if languages:
        cand = cand[cand["language"].isin(languages)]
    if exclude_ids:
        cand = cand[~cand["movie_id"].isin(exclude_ids)]
    cand = cand.copy()
    if cand.empty:
        return Shortlist(cand.assign(mood_overlap=0, fav_overlap=0, score=0), 0)

    cand["mood_overlap"] = cand["genre_list"].map(lambda g: len(mood & set(g)))
    cand["fav_overlap"] = cand["genre_list"].map(lambda g: len(fav_genres & set(g)))
    # language bonus only when the user did not pick languages explicitly
    use_lang_bonus = not languages and bool(fav_langs)
    cand["lang_bonus"] = cand["language"].isin(fav_langs).astype(int) if use_lang_bonus else 0
    cand["score"] = 2 * cand["mood_overlap"] + cand["fav_overlap"] + cand["lang_bonus"]

    matched = cand[(cand["mood_overlap"] + cand["fav_overlap"]) > 0]
    matched = matched.sort_values(["score", "rating", "year"], ascending=False)
    return Shortlist(matched.head(limit).reset_index(drop=True), int(len(matched)))


# --------------------------------------------------------------------------- #
# Ranking / explanation
# --------------------------------------------------------------------------- #
@dataclass
class Recommendation:
    movie_id: str
    title: str
    year: int
    rating: float
    language: str
    genres: list[str]
    reason: str
    why: str = ""
    source: str = "ai"   # "ai" | "auto"


def _rec_from_row(row, reason: str, why: str, source: str) -> Recommendation:
    return Recommendation(
        movie_id=str(row["movie_id"]), title=str(row["title"]), year=int(row["year"]),
        rating=float(row["rating"]), language=str(row["language"]),
        genres=list(row["genre_list"]), reason=reason, why=why, source=source,
    )


def _auto_text(row, mood_genres: list[str], fav_df: pd.DataFrame) -> tuple[str, str]:
    shared_mood = [g for g in row["genre_list"] if g in set(mood_genres)]
    if shared_mood:
        reason = f"Matches your mood through {', '.join(shared_mood)}; rated {row['rating']:.1f}/10."
    else:
        reason = f"Shares genres with your favourites; rated {row['rating']:.1f}/10."
    why = ""
    if len(fav_df):
        best, best_shared = None, []
        for _, fav in fav_df.iterrows():
            shared = [g for g in row["genre_list"] if g in fav["genre_list"]]
            if len(shared) > len(best_shared):
                best, best_shared = fav, shared
        if best is not None:
            why = f"Shares {', '.join(best_shared)} with your favourite {best['title']}."
    return reason, why


def validate_ranking(data, shortlist_df: pd.DataFrame, n: int) -> tuple[list[Recommendation], int]:
    """Keep only AI picks whose movie_id is in the shortlist. Returns (recs, dropped)."""
    items = data.get("recommendations") if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise AIError("The AI's ranking had an unexpected structure.")
    by_id = {str(r["movie_id"]): r for _, r in shortlist_df.iterrows()}
    recs: list[Recommendation] = []
    seen: set[str] = set()
    dropped = 0
    for item in items:
        if not isinstance(item, dict):
            dropped += 1
            continue
        raw_id = item.get("movie_id")
        try:
            mid = str(int(float(raw_id)))
        except (TypeError, ValueError):
            mid = str(raw_id).strip()
        if mid not in by_id:
            dropped += 1          # outside the shortlist -> never shown
            continue
        if mid in seen:
            continue
        reason = _clean(item.get("reason"), 200)
        if not reason:
            dropped += 1
            continue
        seen.add(mid)
        recs.append(_rec_from_row(by_id[mid], reason, _clean(item.get("why_you_may_like_it"), 320), "ai"))
        if len(recs) == n:
            break
    return recs, dropped


def rank_candidates(
    shortlist_df: pd.DataFrame, mood_text: str, mood_genres: list[str], fav_df: pd.DataFrame,
    chat: Optional[ChatFn], version: str, top_n: int = TOP_N,
) -> tuple[list[Recommendation], list[str], int]:
    """Returns (recommendations, notices, dropped_invalid_count)."""
    n = min(top_n, len(shortlist_df))
    notices: list[str] = []
    dropped = 0
    recs: list[Recommendation] = []

    if chat is None:
        notices.append("AI is unavailable, so results are ranked by pandas only (reasons are auto-generated).")
    else:
        cols = ["movie_id", "title", "language", "genres", "year", "rating", "plot"]
        payload = {
            "mood": mood_text,
            "mood_genres": mood_genres,
            "favourites": json.loads(fav_df[["title", "genres", "language"]].head(5).to_json(orient="records")) if len(fav_df) else [],
            "candidates": json.loads(shortlist_df[cols].to_json(orient="records")),
        }
        try:
            system = load_prompt("ranking", version).replace("{top_n}", str(n))
            data = call_json(chat, system, json.dumps(payload, ensure_ascii=False), 0.2)
            recs, dropped = validate_ranking(data, shortlist_df, n)
            if dropped:
                notices.append(f"{dropped} AI suggestion(s) were discarded because they were not in the shortlist.")
        except AIError as exc:
            notices.append(f"AI ranking failed: {exc} Showing a pandas-based ranking instead.")

    if len(recs) < n:   # top up from the shortlist only (never from outside it)
        if chat is not None and recs:
            notices.append("The AI returned fewer valid picks than expected; the rest are ranked by pandas.")
        have = {r.movie_id for r in recs}
        for _, row in shortlist_df.iterrows():
            if len(recs) == n:
                break
            if str(row["movie_id"]) in have:
                continue
            reason, why = _auto_text(row, mood_genres, fav_df)
            recs.append(_rec_from_row(row, reason, why, "auto"))
    return recs, notices, dropped


# --------------------------------------------------------------------------- #
# End-to-end pipeline
# --------------------------------------------------------------------------- #
@dataclass
class Result:
    status: str                      # ok | few | none | invalid_input
    message: str = ""
    notices: list[str] = field(default_factory=list)
    mood: Optional[MoodResult] = None
    favourites: Optional[pd.DataFrame] = None
    not_found: list[str] = field(default_factory=list)
    fuzzy: list[str] = field(default_factory=list)
    shortlist: Optional[pd.DataFrame] = None
    total_matches: int = 0
    recs: list[Recommendation] = field(default_factory=list)
    dropped_invalid: int = 0
    excluded_count: int = 0          # already-watched titles removed from the candidate pool

    @property
    def ai_used(self) -> bool:
        return any(r.source == "ai" for r in self.recs)


def recommend(
    df: pd.DataFrame, mood_text: str, fav_text: str, languages: list[str] | None = None,
    exclude_watched: bool = True, watched_text: str = "", chat: Optional[ChatFn] = None,
    ranking_prompt: str = "v1", mood_prompt: str = "v1",
) -> Result:
    languages = languages or []
    favs = find_titles(df, fav_text)
    watched = find_titles(df, watched_text)
    res = Result(status="ok", favourites=favs.matched, not_found=favs.not_found + watched.not_found, fuzzy=favs.fuzzy + watched.fuzzy)

    if not (mood_text or "").strip() and favs.matched.empty:
        res.status = "invalid_input"
        res.message = (
            "None of the favourites you typed are in the catalogue and no mood was given. "
            "Enter a mood and/or at least one favourite that exists in the catalogue."
            if split_titles(fav_text) else
            "Enter a mood and/or the movies you liked so I have something to work with."
        )
        return res

    res.mood = map_mood(mood_text, all_genres(df), chat, mood_prompt)
    if res.mood.note:
        res.notices.append(res.mood.note)

    if not res.mood.genres and favs.matched.empty:
        res.status = "none"
        res.message = "I could not turn that mood into catalogue genres and no favourites were found, so there is nothing to base picks on."
        return res

    exclude_ids: set[str] = set()
    if exclude_watched:
        exclude_ids = set(favs.matched["movie_id"]) | set(watched.matched["movie_id"])
    res.excluded_count = len(exclude_ids)

    sl =build_shortlist(df, res.mood.genres, favs.matched, languages, exclude_ids)
    res.shortlist, res.total_matches = sl.df, sl.total_matches
    if sl.df.empty:
        res.status = "none"
        res.message = "No movies in the catalogue match those genres/languages (after exclusions). Try a different mood or fewer filters."
        return res

    recs, notices, dropped = rank_candidates(sl.df, mood_text, res.mood.genres, favs.matched, chat, ranking_prompt)
    res.recs, res.dropped_invalid = recs, dropped
    res.notices.extend(notices)
    if sl.total_matches < MIN_RESULTS:
        res.status = "few"
        res.message = (
            f"Only {sl.total_matches} movie(s) in the catalogue match. "
            "Showing exactly those instead of padding the list with weaker matches."
        )
    return res
