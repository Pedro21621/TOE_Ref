import streamlit as st
import pandas as pd
import io
import json
import os
import glob
from datetime import datetime
from urllib.request import urlopen, Request
from PIL import Image
from pathlib import Path

# -----------------------------------
# CONFIG
# -----------------------------------
st.set_page_config(page_title="Equipment Reference Tool",
                   layout="wide",
                   initial_sidebar_state="expanded")

FALLBACK_IMAGE = "fallback.png"          # Optional fallback image
ANNOTATIONS_FILE = "annotations.csv"     # Where analyst notes are stored


# -----------------------------------
# HELPERS
# -----------------------------------
def load_odin_csv():
    """Load odin.csv from working directory only."""
    if not os.path.exists("odin.csv"):
        st.error("❌ odin.csv not found. Place odin.csv in the same directory as streamlit_app.py.")
        st.stop()
    try:
        return pd.read_csv("odin.csv")
    except Exception as e:
        st.error(f"Failed to read odin.csv: {e}")
        st.stop()


def is_url_ok(url):
    """Light URL check before loading."""
    try:
        req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urlopen(req, timeout=4) as r:
            return r.status < 400
    except:
        return False


def split_image_urls(val):
    """Split URLs by common separators."""
    if pd.isna(val):
        return []
    s = str(val).strip()
    for sep in ["|", ",", ";"]:
        if sep in s:
            parts = [p.strip() for p in s.split(sep) if p.strip()]
            return parts
    return [s] if s else []


def save_note(title, text):
    rec = {"title": title, "note": text, "timestamp": datetime.utcnow().isoformat()}
    df = pd.DataFrame([rec])
    if not os.path.exists(ANNOTATIONS_FILE):
        df.to_csv(ANNOTATIONS_FILE, index=False)
    else:
        df.to_csv(ANNOTATIONS_FILE, mode="a", header=False, index=False)


def render_image_list(urls, width):
    """Render one or more images with fallback; never returns anything."""
    shown = False
    for u in urls:
        try:
            if u.startswith("http") and is_url_ok(u):
                st.image(u, width=width, use_container_width=False)
                shown = True
            elif os.path.exists(u):
                img = Image.open(u)
                st.image(img, width=width, use_container_width=False)
                shown = True
        except:
            pass

    if not shown:
        if os.path.exists(FALLBACK_IMAGE):
            st.image(FALLBACK_IMAGE, width=width)
        else:
            st.info("Image unavailable.")


# -----------------------------------
# LOAD DATA
# -----------------------------------
df = load_odin_csv()

# Normalize columns
df = df.rename(columns={
    "image src": "image_src",
    "categories": "categories",
    "title": "title"
})

df["title"] = df["title"].astype(str)
df["image_src"] = df["image_src"].astype(str)
df["cat_list"] = df["categories"].astype(str).apply(lambda x: [p.strip() for p in x.split(",")])


# Category levels
df["domain"] = df["cat_list"].apply(lambda x: x[0] if len(x) > 0 else "Unknown")
df["system_type"] = df["cat_list"].apply(lambda x: x[1] if len(x) > 1 else "Unknown")
df["sub_type"] = df["cat_list"].apply(lambda x: x[2] if len(x) > 2 else "Unknown")
df["role"] = df["cat_list"].apply(lambda x: x[3] if len(x) > 3 else "Unknown")


# -----------------------------------
# SIDEBAR FILTERS
# -----------------------------------
st.sidebar.title("Filters & Search")

query = st.sidebar.text_input("Search Title")

domain_sel = st.sidebar.selectbox("Domain", ["All"] + sorted(df["domain"].unique()))
system_sel = st.sidebar.selectbox("System Type", ["All"] + sorted(df["system_type"].unique()))
sub_sel = st.sidebar.selectbox("Sub-Type", ["All"] + sorted(df["sub_type"].unique()))
role_sel = st.sidebar.selectbox("Role", ["All"] + sorted(df["role"].unique()))

img_width = st.sidebar.slider("Image Width", 250, 700, 390, 10)

if os.path.exists(ANNOTATIONS_FILE):
    st.sidebar.download_button("Download Annotations",
                               data=open(ANNOTATIONS_FILE, "rb"),
                               file_name="annotations.csv")

st.sidebar.markdown("—")
st.sidebar.caption("Use filters + Prev/Next for quick reference workflow.")


# -----------------------------------
# APPLY FILTERS
# -----------------------------------
filtered = df.copy()

if query:
    filtered = filtered[filtered["title"].str.contains(query, case=False)]

if domain_sel != "All":
    filtered = filtered[filtered["domain"] == domain_sel]

if system_sel != "All":
    filtered = filtered[filtered["system_type"] == system_sel]

if sub_sel != "All":
    filtered = filtered[filtered["sub_type"] == sub_sel]

if role_sel != "All":
    filtered = filtered[filtered["role"] == role_sel]

# Guard empty results
if filtered.empty:
    st.warning("No results for these filters.")
    st.stop()


# -----------------------------------
# SELECTION + NAVIGATION
# -----------------------------------
names = filtered["title"].tolist()

if "idx" not in st.session_state:
    st.session_state.idx = 0

def clamp():
    st.session_state.idx = max(0, min(st.session_state.idx, len(names)-1))

clamp()

col_prev, col_next = st.columns([1,1])
with col_prev:
    if st.button("◀ Prev"):
        st.session_state.idx -= 1
        clamp()
with col_next:
    if st.button("Next ▶"):
        st.session_state.idx += 1
        clamp()

selected_title = st.selectbox("Select System", names, index=st.session_state.idx)
st.session_state.idx = names.index(selected_title)

row = filtered[filtered["title"] == selected_title].iloc[0]


# -----------------------------------
# PAGE HEADER
# -----------------------------------
st.markdown(
    f"<h1 style='margin-bottom:4px;'>{row['title']}</h1>",
    unsafe_allow_html=True
)
st.caption(row["categories"])


# -----------------------------------
# MAIN LAYOUT
# -----------------------------------
left, right = st.columns([1,1.4])

with left:
    st.subheader("Reference Image")
    urls = split_image_urls(row["image_src"])
    render_image_list(urls, width=img_width)

with right:
    st.subheader("Notes for Annotators")

    # Load last note for this system
    last = ""
    if os.path.exists(ANNOTATIONS_FILE):
        try:
            ann = pd.read_csv(ANNOTATIONS_FILE)
            match = ann[ann["title"] == row["title"]]
            if not match.empty:
                last = match.iloc[-1]["note"]
        except:
            pass

    txt = st.text_area("Enter notes", value=last, height=200)

    c1, c2 = st.columns([1,1])
    with c1:
        if st.button("Save Note"):
            save_note(row["title"], txt)
            st.success("Saved.")
    with c2:
        if st.button("Clear"):
            txt = ""

    st.markdown("---")
    st.subheader("Record Export")

    js = json.dumps({
        "title": row["title"],
        "categories": row["categories"],
        "image_src": row["image_src"],
    }, indent=2)

    st.download_button("Download JSON", js, file_name="record.json")

    csv_out = io.StringIO()
    pd.DataFrame([row]).to_csv(csv_out, index=False)
    st.download_button("Download CSV", csv_out.getvalue(), file_name="record.csv")


# -----------------------------------
# FOOTER
# -----------------------------------
st.caption("Equipment Reference Tool")
