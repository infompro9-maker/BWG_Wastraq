# dashboard.py (same as provided earlier; saves time I'll paste the full code)
import os, time
import streamlit as st
import pandas as pd
from sqlalchemy import create_engine, text

DB_URL = "postgresql+psycopg2://postgres:admin123@localhost:5432/waste_management_db"
EXCEL_FILE = os.path.join(os.path.dirname(__file__), "..", "backend", "submissions.xlsx")
POLL_INTERVAL_SECONDS = 7

st.set_page_config(page_title="Waste Dashboard", layout="wide")
engine = create_engine(DB_URL)

def get_db_max_ts():
    try:
        with engine.connect() as conn:
            res = conn.execute(text("SELECT MAX(timestamp) FROM submissions"))
            max_ts = res.scalar()
        if max_ts is None:
            return pd.Timestamp("1970-01-01")
        return pd.to_datetime(max_ts)
    except Exception:
        return pd.Timestamp("1970-01-01")

def get_excel_mtime():
    try:
        return os.path.getmtime(EXCEL_FILE)
    except Exception:
        return 0.0

def load_full_combined():
    try:
        df_db = pd.read_sql("SELECT * FROM submissions ORDER BY timestamp DESC", engine)
        if not df_db.empty:
            df_db['timestamp'] = pd.to_datetime(df_db['timestamp'])
    except Exception:
        df_db = pd.DataFrame()
    if os.path.exists(EXCEL_FILE):
        try:
            df_excel = pd.read_excel(EXCEL_FILE)
            if 'timestamp' in df_excel.columns:
                df_excel['timestamp'] = pd.to_datetime(df_excel['timestamp'])
        except Exception:
            df_excel = pd.DataFrame()
    else:
        df_excel = pd.DataFrame()
    if df_db.empty and df_excel.empty:
        df_all = pd.DataFrame()
    elif df_db.empty:
        df_all = df_excel.copy()
    elif df_excel.empty:
        df_all = df_db.copy()
    else:
        df_all = pd.concat([df_db, df_excel], ignore_index=True)
    for col in ['zone','ward','entity_name','picker_name','segregated','quantity_kg']:
        if col not in df_all.columns:
            df_all[col] = pd.NA
    if 'timestamp' in df_all.columns:
        df_all = df_all.drop_duplicates(subset=['timestamp','zone','ward','picker_name','quantity_kg'], keep='last')
        df_all = df_all.sort_values('timestamp', ascending=False).reset_index(drop=True)
        df_all['date'] = df_all['timestamp'].dt.date
    else:
        df_all['date'] = pd.NaT
    return df_all

if 'last_db_ts' not in st.session_state:
    st.session_state['last_db_ts'] = get_db_max_ts()
if 'last_excel_mtime' not in st.session_state:
    st.session_state['last_excel_mtime'] = get_excel_mtime()
if 'df_cached' not in st.session_state:
    st.session_state['df_cached'] = load_full_combined()
    st.session_state['last_db_ts'] = get_db_max_ts()
    st.session_state['last_excel_mtime'] = get_excel_mtime()
    st.session_state['last_checked'] = time.time()

# Poll check
if st.button("Manual refresh"):
    st.session_state['df_cached'] = load_full_combined()
    st.session_state['last_db_ts'] = get_db_max_ts()
    st.session_state['last_excel_mtime'] = get_excel_mtime()
    st.session_state['last_checked'] = time.time()
    st.experimental_rerun()

# lightweight automatic check (non-blocking)
current_db_max = get_db_max_ts()
current_excel_mtime = get_excel_mtime()
if current_db_max > st.session_state['last_db_ts'] or current_excel_mtime > st.session_state['last_excel_mtime']:
    st.session_state['last_db_ts'] = current_db_max
    st.session_state['last_excel_mtime'] = current_excel_mtime
    st.session_state['df_cached'] = load_full_combined()
    st.session_state['last_checked'] = time.time()
    st.experimental_rerun()

df = st.session_state['df_cached']

st.title("♻ Waste Management Dashboard (DB + Excel)")

if df.empty:
    st.info("No data yet.")
else:
    # Filters
    st.sidebar.header("Filters")
    zones = ["All"] + sorted(df['zone'].dropna().unique().tolist())
    zone = st.sidebar.selectbox("Zone", zones)
    if zone != "All":
        df = df[df['zone'] == zone]
    ward_list = ["All"] + sorted(df['ward'].dropna().unique().tolist())
    ward = st.sidebar.selectbox("Ward", ward_list)
    if ward != "All":
        df = df[df['ward'] == ward]
    pickers = ["All"] + sorted(df['picker_name'].dropna().unique().tolist())
    picker = st.sidebar.selectbox("Picker", pickers)
    if picker != "All":
        df = df[df['picker_name'] == picker]
    entities = ["All"] + sorted(df['entity_name'].dropna().unique().tolist())
    ent = st.sidebar.selectbox("Entity", entities)
    if ent != "All":
        df = df[df['entity_name'] == ent]
    seg_opts = ["All"] + sorted([s for s in df['segregated'].dropna().unique()]) if 'segregated' in df.columns else ["All"]
    seg = st.sidebar.selectbox("Segregated?", seg_opts)
    if seg != "All":
        df = df[df['segregated'] == seg]
    min_date = pd.to_datetime(df['date'].min()) if not df['date'].isna().all() else pd.to_datetime("1970-01-01")
    max_date = pd.to_datetime(df['date'].max()) if not df['date'].isna().all() else pd.to_datetime("2100-01-01")
    dr = st.sidebar.date_input("Date range", value=[min_date.date(), max_date.date()])
    if isinstance(dr, list) and len(dr) == 2:
        df = df[(df['date'] >= dr[0]) & (df['date'] <= dr[1])]

    c1,c2,c3 = st.columns(3)
    c1.metric("Total submissions", len(df))
    c2.metric("Total KG", round(df['quantity_kg'].sum() if 'quantity_kg' in df.columns else 0, 2))
    c3.metric("Today's submissions", int(df[df['date']==pd.Timestamp.utcnow().date()].shape[0]))

    st.subheader("Filtered data")
    display_cols = [c for c in ['timestamp','zone','ward','entity_name','picker_name','segregated','quantity_kg','location'] if c in df.columns]
    st.dataframe(df[display_cols].reset_index(drop=True), height=420)

    st.subheader("Zone-wise KG")
    zone_group = df.groupby('zone')['quantity_kg'].sum().reset_index()
    if not zone_group.empty:
        st.bar_chart(zone_group.set_index('zone'))

    st.subheader("Daily Trend")
    daily = df.groupby('date')['quantity_kg'].sum().reset_index()
    if not daily.empty:
        st.line_chart(daily.set_index('date'))
