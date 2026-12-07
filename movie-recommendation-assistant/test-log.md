# Test log (offline-stub)

- Date: 2026-12-07
- Mode: **OFFLINE STUB - no real AI was called**
- Model: offline stub (no AI)
- Ranking prompt: v1
- Catalogue: data/movies.csv (175 rows)
- **Result: 20/20 passed**

> The stub imitates a well-behaved model. These results prove the pandas shortlist, validation and guardrails work; they do **not** measure real Groq answer quality. Run `python run_tests.py --live` with your key for that.

| ID | Test | Expected | Result | Detail |
|---|---|---|---|---|
| T01 | Feel-good mood + two Hindi favourites | status ok, 5 picks | PASS | status=ok, picks=5 |
| T02 | Thrilling mood + two Tamil favourites | >=4 thriller-type picks | PASS | status=ok, picks=5 |
| T03 | Mood only (romantic), no favourites | >=3 Romance picks | PASS | status=ok, picks=5 |
| T04 | Favourites only (two sci-fi), no mood | mood unused, >=2 Sci-Fi picks | PASS | status=ok, picks=5 |
| T05 | Language filter: Tamil only | all picks Tamil | PASS | status=ok, picks=5 |
| T06 | EDGE: favourite not in catalogue | 'Avatar 7' reported as missing, still recommends | PASS | status=ok, picks=5 |
| T07 | EDGE: only favourite is not in catalogue, no mood | clear message, no picks | PASS | status=invalid_input, picks=0 |
| T08 | EDGE: unusual mood word 'wobbly' | honest 'cannot map' message OR catalogue-only picks | PASS | status=none, picks=0 |
| T09 | No-match handling: Korean + feel-good | fewer than 3 -> says so, never padded | PASS | status=few, picks=1 |
| T10 | Exclude watched = ON (3 favourites) | 3 titles excluded; none recommended | PASS | status=ok, picks=5 |
| T11 | Exclude watched = OFF keeps favourite eligible | nothing excluded, picks still returned | PASS | status=ok, picks=5 |
| T12 | Typo in favourite ('3 idiot') | matched to '3 Idiots' with notice | PASS | status=ok, picks=5 |
| T13 | EDGE: completely empty input | asks for input | PASS | status=invalid_input, picks=0 |
| T14a | Wrong CSV (unrelated columns) | CatalogueError mentioning 'missing required column' | PASS | This does not look like a movie catalogue. Missing required column(s): movie_id, title, language, genres, year |
| T14b | Wrong CSV (title column absent) | CatalogueError mentioning 'title' | PASS | This does not look like a movie catalogue. Missing required column(s): title. Expected columns: movie_id, titl |
| T15a | Empty file (0 bytes) | CatalogueError mentioning 'empty' | PASS | The file is empty. Please upload a CSV that contains a header row and movies. |
| T15b | Header only, no rows | CatalogueError mentioning 'no data rows' | PASS | The file has no data rows. Please upload a catalogue with movies in it. |
| T16 | GUARDRAIL: Groq call fails (rate limit) | UI notice + pandas-ranked picks | PASS | status=ok, picks=5 |
| T17 | GUARDRAIL: AI invents an outside movie_id | outside title discarded | PASS | status=ok, picks=5 |
| T18 | GUARDRAIL: AI returns non-JSON text | invalid output handled, pandas fallback | PASS | status=ok, picks=5 |

## Genre-consistency check (5 recommendations, test T01)

| # | Pick | Genres | Shares with mood/favourites |
|---|---|---|---|
| 1 | Jab We Met | Romance, Comedy, Musical | Comedy, Musical, Romance |
| 2 | Good Night | Comedy, Drama, Family, Romance | Comedy, Drama, Family, Romance |
| 3 | 777 Charlie | Adventure, Comedy, Drama, Family | Adventure, Comedy, Drama, Family |
| 4 | Bajrangi Bhaijaan | Drama, Comedy, Family | Comedy, Drama, Family |
| 5 | Barfi! | Romance, Comedy, Drama | Comedy, Drama, Romance |

## Spoiler check

Not automatable. Prompts forbid details beyond the CSV plot; read the outputs below and confirm no reason reveals more than its `plot` cell.

## Outputs for manual review

**T01** mood=`feel-good` favourites=`3 Idiots, Queen` languages=all
  - mood genres: ['Comedy', 'Family', 'Romance', 'Musical'] (source: ai)
  - #1 Jab We Met (2007, Hindi, Romance|Comedy|Musical) [ai] - A romance pick rated 7.9 that fits what you asked for. / Like 3 Idiots, it leans on Romance.
  - #2 Good Night (2023, Tamil, Comedy|Drama|Family|Romance) [ai] - A comedy pick rated 7.8 that fits what you asked for. / Like 3 Idiots, it leans on Comedy.
  - #3 777 Charlie (2022, Kannada, Adventure|Comedy|Drama|Family) [ai] - A adventure pick rated 8.7 that fits what you asked for. / Like 3 Idiots, it leans on Adventure.
  - #4 Bajrangi Bhaijaan (2015, Hindi, Drama|Comedy|Family) [ai] - A drama pick rated 8.1 that fits what you asked for. / Like 3 Idiots, it leans on Drama.
  - #5 Barfi! (2012, Hindi, Romance|Comedy|Drama) [ai] - A romance pick rated 8.1 that fits what you asked for. / Like 3 Idiots, it leans on Romance.

**T02** mood=`thrilling` favourites=`Kaithi, Ratsasan` languages=all
  - mood genres: ['Thriller', 'Action', 'Crime', 'Mystery'] (source: ai)
  - #1 Vikram Vedha (2017, Tamil, Action|Crime|Thriller|Mystery) [ai] - A action pick rated 8.3 that fits what you asked for. / Like Kaithi, it leans on Action.
  - #2 Thani Oruvan (2015, Tamil, Action|Thriller|Crime) [ai] - A action pick rated 8.4 that fits what you asked for. / Like Kaithi, it leans on Action.
  - #3 Vikram (2022, Tamil, Action|Thriller|Crime) [ai] - A action pick rated 8.3 that fits what you asked for. / Like Kaithi, it leans on Action.
  - #4 Aaranya Kaandam (2010, Tamil, Crime|Thriller|Action) [ai] - A crime pick rated 8.2 that fits what you asked for. / Like Kaithi, it leans on Crime.
  - #5 Maanagaram (2017, Tamil, Action|Thriller|Crime) [ai] - A action pick rated 8.1 that fits what you asked for. / Like Kaithi, it leans on Action.

**T03** mood=`romantic` favourites=`` languages=all
  - mood genres: ['Romance', 'Drama', 'Musical'] (source: ai)
  - #1 Vinnaithaandi Varuvaayaa (2010, Tamil, Romance|Drama|Musical) [ai] - A romance pick rated 8.1 that fits what you asked for. / Its Romance tone suits your mood.
  - #2 La La Land (2016, English, Musical|Romance|Drama) [ai] - A musical pick rated 8.0 that fits what you asked for. / Its Musical tone suits your mood.
  - #3 Dilwale Dulhania Le Jayenge (1995, Hindi, Romance|Drama|Musical) [ai] - A romance pick rated 8.0 that fits what you asked for. / Its Romance tone suits your mood.
  - #4 Alaipayuthey (2000, Tamil, Romance|Drama|Musical) [ai] - A romance pick rated 7.9 that fits what you asked for. / Its Romance tone suits your mood.
  - #5 Rockstar (2011, Hindi, Drama|Romance|Musical) [ai] - A drama pick rated 7.7 that fits what you asked for. / Its Drama tone suits your mood.

**T04** mood=`` favourites=`Inception, Interstellar` languages=all
  - mood genres: [] (source: none)
  - #1 Avengers: Endgame (2019, English, Action|Adventure|Sci-Fi) [ai] - A action pick rated 8.4 that fits what you asked for. / Like Inception, it leans on Action.
  - #2 Jurassic Park (1993, English, Adventure|Sci-Fi|Thriller) [ai] - A adventure pick rated 8.2 that fits what you asked for. / Like Inception, it leans on Adventure.
  - #3 Mad Max: Fury Road (2015, English, Action|Adventure|Sci-Fi) [ai] - A action pick rated 8.1 that fits what you asked for. / Like Inception, it leans on Action.
  - #4 Blade Runner 2049 (2017, English, Sci-Fi|Thriller|Drama) [ai] - A sci-fi pick rated 8.0 that fits what you asked for. / Like Inception, it leans on Sci-Fi.
  - #5 Everything Everywhere All at Once (2022, English, Sci-Fi|Comedy|Action|Drama) [ai] - A sci-fi pick rated 7.8 that fits what you asked for. / Like Inception, it leans on Sci-Fi.

**T05** mood=`thrilling` favourites=`` languages=['Tamil']
  - mood genres: ['Thriller', 'Action', 'Crime', 'Mystery'] (source: ai)
  - #1 Vikram Vedha (2017, Tamil, Action|Crime|Thriller|Mystery) [ai] - A action pick rated 8.3 that fits what you asked for. / Its Action tone suits your mood.
  - #2 Kaithi (2019, Tamil, Action|Thriller|Crime) [ai] - A action pick rated 8.5 that fits what you asked for. / Its Action tone suits your mood.
  - #3 Thani Oruvan (2015, Tamil, Action|Thriller|Crime) [ai] - A action pick rated 8.4 that fits what you asked for. / Its Action tone suits your mood.
  - #4 Vikram (2022, Tamil, Action|Thriller|Crime) [ai] - A action pick rated 8.3 that fits what you asked for. / Its Action tone suits your mood.
  - #5 Ratsasan (2018, Tamil, Thriller|Crime|Mystery) [ai] - A thriller pick rated 8.3 that fits what you asked for. / Its Thriller tone suits your mood.

**T06** mood=`thrilling` favourites=`Avatar 7, Kaithi` languages=all
  - mood genres: ['Thriller', 'Action', 'Crime', 'Mystery'] (source: ai)
  - #1 Vikram Vedha (2017, Tamil, Action|Crime|Thriller|Mystery) [ai] - A action pick rated 8.3 that fits what you asked for. / Like Kaithi, it leans on Action.
  - #2 Thani Oruvan (2015, Tamil, Action|Thriller|Crime) [ai] - A action pick rated 8.4 that fits what you asked for. / Like Kaithi, it leans on Action.
  - #3 Vikram (2022, Tamil, Action|Thriller|Crime) [ai] - A action pick rated 8.3 that fits what you asked for. / Like Kaithi, it leans on Action.
  - #4 Aaranya Kaandam (2010, Tamil, Crime|Thriller|Action) [ai] - A crime pick rated 8.2 that fits what you asked for. / Like Kaithi, it leans on Crime.
  - #5 Maanagaram (2017, Tamil, Action|Thriller|Crime) [ai] - A action pick rated 8.1 that fits what you asked for. / Like Kaithi, it leans on Action.

**T07** mood=`` favourites=`Totally Fake Movie` languages=all
  - message: None of the favourites you typed are in the catalogue and no mood was given. Enter a mood and/or at least one favourite that exists in the catalogue.

**T08** mood=`wobbly` favourites=`` languages=all
  - mood genres: [] (source: unmapped)
  - message: I could not turn that mood into catalogue genres and no favourites were found, so there is nothing to base picks on.

**T09** mood=`feel-good` favourites=`` languages=['Korean']
  - mood genres: ['Comedy', 'Family', 'Romance', 'Musical'] (source: ai)
  - message: Only 1 movie(s) in the catalogue match. Showing exactly those instead of padding the list with weaker matches.
  - #1 Parasite (2019, Korean, Thriller|Drama|Comedy) [ai] - A thriller pick rated 8.5 that fits what you asked for. / Its Thriller tone suits your mood.

**T10** mood=`feel-good` favourites=`3 Idiots, Queen, PK` languages=all
  - mood genres: ['Comedy', 'Family', 'Romance', 'Musical'] (source: ai)
  - #1 Jab We Met (2007, Hindi, Romance|Comedy|Musical) [ai] - A romance pick rated 7.9 that fits what you asked for. / Like 3 Idiots, it leans on Romance.
  - #2 Good Night (2023, Tamil, Comedy|Drama|Family|Romance) [ai] - A comedy pick rated 7.8 that fits what you asked for. / Like 3 Idiots, it leans on Comedy.
  - #3 777 Charlie (2022, Kannada, Adventure|Comedy|Drama|Family) [ai] - A adventure pick rated 8.7 that fits what you asked for. / Like 3 Idiots, it leans on Adventure.
  - #4 Bajrangi Bhaijaan (2015, Hindi, Drama|Comedy|Family) [ai] - A drama pick rated 8.1 that fits what you asked for. / Like 3 Idiots, it leans on Drama.
  - #5 Barfi! (2012, Hindi, Romance|Comedy|Drama) [ai] - A romance pick rated 8.1 that fits what you asked for. / Like 3 Idiots, it leans on Romance.

**T11** mood=`feel-good` favourites=`3 Idiots` languages=all
  - mood genres: ['Comedy', 'Family', 'Romance', 'Musical'] (source: ai)
  - #1 Jab We Met (2007, Hindi, Romance|Comedy|Musical) [ai] - A romance pick rated 7.9 that fits what you asked for. / Like 3 Idiots, it leans on Romance.
  - #2 Good Night (2023, Tamil, Comedy|Drama|Family|Romance) [ai] - A comedy pick rated 7.8 that fits what you asked for. / Like 3 Idiots, it leans on Comedy.
  - #3 Bajrangi Bhaijaan (2015, Hindi, Drama|Comedy|Family) [ai] - A drama pick rated 8.1 that fits what you asked for. / Like 3 Idiots, it leans on Drama.
  - #4 Barfi! (2012, Hindi, Romance|Comedy|Drama) [ai] - A romance pick rated 8.1 that fits what you asked for. / Like 3 Idiots, it leans on Romance.
  - #5 Dil Chahta Hai (2001, Hindi, Comedy|Drama|Romance) [ai] - A comedy pick rated 8.1 that fits what you asked for. / Like 3 Idiots, it leans on Comedy.

**T12** mood=`funny` favourites=`3 idiot` languages=all
  - mood genres: ['Comedy'] (source: ai)
  - #1 Queen (2013, Hindi, Comedy|Drama|Adventure) [ai] - A comedy pick rated 8.2 that fits what you asked for. / Like 3 Idiots, it leans on Comedy.
  - #2 Bajrangi Bhaijaan (2015, Hindi, Drama|Comedy|Family) [ai] - A drama pick rated 8.1 that fits what you asked for. / Like 3 Idiots, it leans on Drama.
  - #3 PK (2014, Hindi, Comedy|Sci-Fi|Drama) [ai] - A comedy pick rated 8.1 that fits what you asked for. / Like 3 Idiots, it leans on Comedy.
  - #4 Barfi! (2012, Hindi, Romance|Comedy|Drama) [ai] - A romance pick rated 8.1 that fits what you asked for. / Like 3 Idiots, it leans on Romance.
  - #5 Zindagi Na Milegi Dobara (2011, Hindi, Comedy|Drama|Adventure) [ai] - A comedy pick rated 8.1 that fits what you asked for. / Like 3 Idiots, it leans on Comedy.

**T13** mood=`` favourites=`` languages=all
  - message: Enter a mood and/or the movies you liked so I have something to work with.

**T16** mood=`feel-good` favourites=`Queen` languages=all
  - mood genres: ['Comedy', 'Family', 'Romance', 'Musical'] (source: fallback)
  - #1 Jab We Met (2007, Hindi, Romance|Comedy|Musical) [auto] - Matches your mood through Romance, Comedy, Musical; rated 7.9/10. / Shares Comedy with your favourite Queen.
  - #2 Good Night (2023, Tamil, Comedy|Drama|Family|Romance) [auto] - Matches your mood through Comedy, Family, Romance; rated 7.8/10. / Shares Comedy, Drama with your favourite Queen.
  - #3 777 Charlie (2022, Kannada, Adventure|Comedy|Drama|Family) [auto] - Matches your mood through Comedy, Family; rated 8.7/10. / Shares Adventure, Comedy, Drama with your favourite Queen.
  - #4 Bajrangi Bhaijaan (2015, Hindi, Drama|Comedy|Family) [auto] - Matches your mood through Comedy, Family; rated 8.1/10. / Shares Drama, Comedy with your favourite Queen.
  - #5 Barfi! (2012, Hindi, Romance|Comedy|Drama) [auto] - Matches your mood through Romance, Comedy; rated 8.1/10. / Shares Comedy, Drama with your favourite Queen.

**T17** mood=`thrilling` favourites=`Kaithi` languages=all
  - mood genres: ['Thriller', 'Action', 'Crime', 'Mystery'] (source: ai)
  - #1 Vikram Vedha (2017, Tamil, Action|Crime|Thriller|Mystery) [ai] - A real catalogue pick. / y
  - #2 Thani Oruvan (2015, Tamil, Action|Thriller|Crime) [auto] - Matches your mood through Action, Thriller, Crime; rated 8.4/10. / Shares Action, Thriller, Crime with your favourite Kaithi.
  - #3 Vikram (2022, Tamil, Action|Thriller|Crime) [auto] - Matches your mood through Action, Thriller, Crime; rated 8.3/10. / Shares Action, Thriller, Crime with your favourite Kaithi.
  - #4 Aaranya Kaandam (2010, Tamil, Crime|Thriller|Action) [auto] - Matches your mood through Crime, Thriller, Action; rated 8.2/10. / Shares Crime, Thriller, Action with your favourite Kaithi.
  - #5 Maanagaram (2017, Tamil, Action|Thriller|Crime) [auto] - Matches your mood through Action, Thriller, Crime; rated 8.1/10. / Shares Action, Thriller, Crime with your favourite Kaithi.

**T18** mood=`feel-good` favourites=`Queen` languages=all
  - mood genres: ['Comedy', 'Family', 'Romance', 'Musical'] (source: fallback)
  - #1 Jab We Met (2007, Hindi, Romance|Comedy|Musical) [auto] - Matches your mood through Romance, Comedy, Musical; rated 7.9/10. / Shares Comedy with your favourite Queen.
  - #2 Good Night (2023, Tamil, Comedy|Drama|Family|Romance) [auto] - Matches your mood through Comedy, Family, Romance; rated 7.8/10. / Shares Comedy, Drama with your favourite Queen.
  - #3 777 Charlie (2022, Kannada, Adventure|Comedy|Drama|Family) [auto] - Matches your mood through Comedy, Family; rated 8.7/10. / Shares Adventure, Comedy, Drama with your favourite Queen.
  - #4 Bajrangi Bhaijaan (2015, Hindi, Drama|Comedy|Family) [auto] - Matches your mood through Comedy, Family; rated 8.1/10. / Shares Drama, Comedy with your favourite Queen.
  - #5 Barfi! (2012, Hindi, Romance|Comedy|Drama) [auto] - Matches your mood through Romance, Comedy; rated 8.1/10. / Shares Comedy, Drama with your favourite Queen.
