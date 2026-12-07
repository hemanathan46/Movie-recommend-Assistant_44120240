"""Movie Recommendation Assistant - Streamlit UI (T.I.M.E. Generative AI mini-project AI-09)."""
import io
from pathlib import Path

import streamlit as st

import cards
import llm
import recommender as rec

st.set_page_config(page_title="Movie Recommendation Assistant", page_icon="🎬", layout="wide")
st.markdown(cards.CSS, unsafe_allow_html=True)

SAMPLE_CSV = Path(__file__).parent / "data" / "movies.csv"

st.title("🎬 Movie Recommendation Assistant")
st.caption(
    "Tell me a mood and a few movies you loved. Picks come **only** from the catalogue CSV; "
    "pandas builds the shortlist and the AI explains the picks."
)

# ---------------------------------------------------------------- catalogue
with st.sidebar:
    st.header("1 · Catalogue")
    uploaded = st.file_uploader("Upload movies.csv", type=["csv"])
    if uploaded is None:
        st.info("No file uploaded - using the bundled sample catalogue.")

try:
    if uploaded is not None:
        df, notes = rec.load_catalogue(io.BytesIO(uploaded.getvalue()))
    else:
        df, notes = rec.load_catalogue(SAMPLE_CSV)
except rec.CatalogueError as exc:
    st.error(f"❌ {exc}")
    st.stop()
except FileNotFoundError:
    st.error("❌ The bundled sample (data/movies.csv) is missing. Upload a catalogue CSV.")
    st.stop()

for note in notes:
    st.warning(note)

chat, ai_status = llm.get_chat()
with st.sidebar:
    st.header("2 · AI")
    if chat is None:
        st.warning(f"{ai_status} The app will still work with pandas-only ranking.")
    else:
        st.success(f"Connected: {ai_status}")
    ranking_prompt = llm.get_setting("PROMPT_VERSION", "v1") or "v1"
    st.caption(f"Ranking prompt version: {ranking_prompt}")

stats = rec.catalogue_stats(df)
c1, c2, c3, c4 = st.columns(4)
c1.metric("Movies", stats["movies"])
c2.metric("Languages", stats["languages"])
c3.metric("Average rating", stats["avg_rating"])
c4.metric("Years", f"{stats['year_min']}–{stats['year_max']}")

with st.expander("Catalogue preview", expanded=False):
    st.dataframe(df[rec.REQUIRED_COLUMNS].head(50))

# ---------------------------------------------------------------- inputs
st.subheader("What are you in the mood for?")
with st.form("ask"):
    left, right = st.columns(2)
    favs = left.text_area(
        "Movies you liked (comma or line separated)",
        placeholder="3 Idiots, Queen, Zindagi Na Milegi Dobara",
        height=110,
    )
    mood = right.text_input("Mood", placeholder="feel-good, thrilling, romantic …")
    langs = right.multiselect(
        "Only these languages (leave empty for all)", sorted(df["language"].unique().tolist())
    )
    exclude = st.checkbox("Exclude already-watched titles", value=True)
    watched = st.text_area(
        "Other movies you have already watched (optional)", placeholder="Kaithi, Inception", height=70
    )
    submitted = st.form_submit_button("Recommend", type="primary")

if submitted:
    with st.spinner("Finding movies…"):
        st.session_state["result"] = rec.recommend(
            df, mood, favs, langs, exclude, watched, chat, ranking_prompt=ranking_prompt
        )

# ---------------------------------------------------------------- output
res = st.session_state.get("result")
if res is not None:
    if res.not_found:
        st.warning("Not in the catalogue (ignored): " + ", ".join(f"“{t}”" for t in res.not_found))
    if res.fuzzy:
        st.info("Matched by closest spelling: " + "; ".join(res.fuzzy))
    for n in res.notices:
        st.info(n)

    if res.status == "invalid_input":
        st.warning(res.message)
    elif res.status == "none":
        st.info(res.message)
    else:
        if res.status == "few":
            st.warning(res.message)
        st.subheader(f"Top {len(res.recs)} recommendation{'s' if len(res.recs) != 1 else ''}")
        st.markdown(cards.grid_html(res.recs), unsafe_allow_html=True)
        st.caption("Reasons use only the plot summary in the CSV (no extra spoilers). Titles, years and ratings come straight from the CSV.")

    if res.status in ("ok", "few"):
        with st.expander("How these were chosen"):
            mood_line = ", ".join(res.mood.genres) if res.mood and res.mood.genres else "none"
            source = res.mood.source if res.mood else "none"
            st.markdown(
                f"- **Mood → genres:** {mood_line} _(source: {source})_\n"
                f"- **Favourites found:** {', '.join(res.favourites['title']) if len(res.favourites) else 'none'}\n"
                f"- **Catalogue movies matching:** {res.total_matches} (counted with pandas); "
                f"top {len(res.shortlist)} sent to the AI\n"
                f"- **Already-watched titles excluded:** {res.excluded_count}\n"
                f"- **AI used for the explanations:** {'yes' if res.ai_used else 'no'}"
            )
            st.dataframe(
                res.shortlist[["title", "language", "genres", "year", "rating", "mood_overlap", "fav_overlap", "score"]]
            )
