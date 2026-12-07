# 🎬 Movie Recommendation Assistant

T.I.M.E. Generative AI mini-project **AI-09** · Streamlit · Groq API · pandas

Name a mood and a few movies you loved. pandas shortlists matching movies from a CSV catalogue; the Groq-hosted LLM ranks the shortlist and explains each pick in one line. Recommendations come **only** from the catalogue.

**Live app:** `TODO - paste your Streamlit Community Cloud link here after deploying`

---

## 1. Problem and dataset source

- **Problem:** help someone choose what to watch from a fixed catalogue, using a mood (e.g. *feel-good*, *thrilling*) and past favourites.
- **Dataset:** `data/movies.csv` - 175 rows, 9 languages (English 72, Hindi 40, Tamil 39, Telugu 8, Malayalam 7, Kannada 3, French 2, Korean 2, Japanese 2).
- **Columns:** `movie_id, title, language, genres (pipe-separated), year, rating, plot`.
- **Source: synthetic / hand-compiled.** Real film titles with original one-line, spoiler-free plot summaries written for this project. Years are the commonly cited release years; **ratings are illustrative approximations, not official IMDb/Kaggle values.** No personal or confidential data.

## 2. AI workflow and prompts

```
CSV upload / bundled sample ──► validate columns (clear error if wrong or empty)
        │
        ▼
favourites typed by user ──► pandas match (exact, then close spelling)
mood typed by user ───────► [LLM call 1] mood → genres as JSON  (prompts/mood_mapping_v1.txt)
        │                        └─ fallback: keyword rules if AI fails or returns nothing
        ▼
pandas shortlist: genre overlap (mood counts double) + language bonus,
                  language filter, exclude already-watched  → top 15 rows
        │
        ▼
[LLM call 2] rank + "reason" + "why you may like it" for ≤5 picks  (prompts/ranking_v1.txt)
        │
        ▼
validation: any movie_id not in the shortlist is dropped; titles/years/ratings on the
cards are read from the CSV, never from the AI  → poster-style cards
```

| Rule from the brief | How it is met |
|---|---|
| Catalogue-only recommendations | `validate_ranking()` discards any `movie_id` outside the shortlist; card data comes from the CSV |
| < 3 matches → say so, don't fill | status `few`: shows exactly the matching movies and a warning |
| Counts/averages/filters by pandas | `catalogue_stats()`, `build_shortlist()`; the LLM never counts or filters |
| Don't paste the whole CSV | Only ≤15 shortlisted rows × 7 columns and ≤5 favourites (title, genres, language) are sent |
| Handle API errors / empty / invalid output | `llm._translate()` gives plain-language errors; invalid JSON is retried once, then a pandas-ranked fallback with auto-generated reasons is shown |
| No hardcoded key | `GROQ_API_KEY` from `st.secrets` or `.env` only |

All prompts live in `prompts/`: `mood_mapping_v1.txt`, `ranking_v1.txt`, `ranking_v2.txt`.

## 3. Model

Default model: **`openai/gpt-oss-120b`** (Groq). Override with the `GROQ_MODEL` secret / env var.
Groq's docs were inconsistent when this was built (the deprecations page lists `llama-3.3-70b-versatile` as shut down on 16 Aug 2026, while the models page still listed it), so check <https://console.groq.com/docs/models> and set `GROQ_MODEL` if the default is unavailable. The app shows a clear message if the model is not found.

## 4. Test results

Run `python run_tests.py` (offline) and `python run_tests.py --live` (real Groq). Full log: **`test-log.md`**.

| Run | Result | Notes |
|---|---|---|
| Offline stub (pipeline + guardrails) | **20 / 20 pass** | Done. Uses a stand-in for the AI, so it proves the pandas logic, validation and fallbacks - not real model quality. |
| Live Groq, prompt v1 | `TODO` | Run `python run_tests.py --live --ranking-prompt v1`, then copy the result here. |

Coverage (18 test inputs + 4 file checks): mood only, favourites only, both, language filter, **favourite not in catalogue**, **unusual mood word**, no-match (Korean + feel-good → 1 result, says so), exclude-watched on/off, typo in a title, empty input, wrong CSV, empty CSV, header-only CSV, Groq failure, AI inventing a title, AI returning non-JSON.

## 5. Improvement and re-test (ONE prompt change)

- **Hypothesis:** v1 reasons tend to be generic ("a great feel-good pick"). 
- **The one change:** `prompts/ranking_v2.txt` = v1 + rule 5: *each reason must name one concrete detail from that movie's plot and one shared genre; never start two reasons the same way.* Nothing else changed.
- **How to re-test:** 
  ```bash
  python run_tests.py --live --ranking-prompt v1
  python run_tests.py --live --ranking-prompt v2
  python run_tests.py --compare        # writes improvement-report.md
  ```
- **Result:** `TODO - paste the table from improvement-report.md and say honestly whether v2 helped.` The metrics are crude proxies on one run each; also read the reasons in the two live logs. If v2 is not clearly better, say so and keep v1. To switch the app, set `PROMPT_VERSION=v2`.

## 6. Responsible AI checks

- **No spoilers:** prompts restrict the AI to the CSV `plot` text. This cannot be checked automatically - review the "Outputs for manual review" section of the live logs. `TODO: record your finding.`
- **Genre consistency of 5 recommendations:** checked automatically for every test case (each pick must share a genre with the mood/favourites); the table for T01 is in `test-log.md` (5/5 consistent in the offline run). Re-check on the live run.
- **No outside titles:** enforced in code (see section 2) and tested (T17).
- **Honest empty results:** unmappable mood, unknown favourites, and too-few matches all produce an explicit message instead of invented picks.
- **Privacy:** sample data contains only public movie information; no personal data is uploaded or stored. HTML on the cards is escaped.

## 7. Run locally

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # then put your GROQ_API_KEY in .env
streamlit run app.py
```
Without a key the app still runs with pandas-only ranking and says so. Unit tests: `python -m unittest discover -s tests`.

## 8. Deploy on Streamlit Community Cloud

1. Push this folder to a GitHub repo (`.env` and `.streamlit/secrets.toml` are git-ignored - never commit a key).
2. share.streamlit.io → **New app** → pick the repo, branch, main file `app.py`.
3. **Advanced settings → Secrets**: `GROQ_API_KEY = "your key"` (optionally `GROQ_MODEL`).
4. Deploy, open the app with no upload (it uses the bundled sample), run a query, then paste the URL at the top of this README.

## 9. Project layout

```
app.py              Streamlit UI
recommender.py      validation, pandas shortlist, mood mapping, ranking validation
llm.py              Groq client, key/model settings, error translation
cards.py            poster-style cards (escaped HTML)
data/movies.csv     175-row sample catalogue
prompts/            all prompts (mood_mapping_v1, ranking_v1, ranking_v2)
run_tests.py        test harness → test-log.md / live logs / improvement report
tests/              unit tests
test-log.md         pass/fail record (offline run included)
.env.example        template, no secrets
```
