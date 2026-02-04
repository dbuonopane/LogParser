import streamlit as st
import sqlite3
import pandas as pd
import plotly.express as px
from datetime import datetime, timedelta
import time


class LogRepository:
    def __init__(self, db_path="log_statistics.db"):
        self.db_path = db_path

    def fetch_logs(self, source_name, start_date, selected_types, unique_only=False):
        try:
            with sqlite3.connect(self.db_path, timeout=10) as conn:
                cols = "MAX(timestamp) as timestamp, service, type, message, message_hash" if unique_only else "*"
                grp = "GROUP BY message_hash" if unique_only else ""
                placeholders = ','.join(['LOWER(?)'] * len(selected_types))
                query = f"""SELECT {cols} FROM logs WHERE source_path=? 
                            AND LOWER(type) IN ({placeholders}) AND date(timestamp) >= ? {grp} ORDER BY timestamp DESC"""
                return pd.read_sql_query(query, conn, params=[source_name] + selected_types + [str(start_date)])
        except Exception:
            return pd.DataFrame()

    def fetch_version(self, source_name):
        try:
            with sqlite3.connect(self.db_path) as conn:
                res = conn.execute("SELECT value FROM metadata WHERE key = ?", (f"version_{source_name}",)).fetchone()
                return res[0] if res else "Not Detected Yet"
        except:
            return "N/A"


class AtlasDashboard:
    def __init__(self):
        st.set_page_config(page_title="Atlas Log Monitor", layout="wide")
        self.repo = LogRepository()
        self.sources = ["Skeleton_Logs", "Wheatley_Logs"]

    def run(self):
        st.title("📊 Atlas Live Log Statistics")

        # Sidebar
        st.sidebar.title("🔍 Controls")
        tf = st.sidebar.selectbox("Timeframe", ["Last 24 Hours", "Last 7 Days", "Last 30 Days"])
        days = {"Last 24 Hours": 1, "Last 7 Days": 7, "Last 30 Days": 30}
        start_date = (datetime.now() - timedelta(days=days[tf])).date()
        selected_types = st.sidebar.multiselect("Filter Types", ["Error", "Warning", "UI Error Pop-Up"],
                                                ["Error", "Warning", "UI Error Pop-Up"])
        unique_only = st.sidebar.toggle("Unique Errors Only", value=False)

        tabs = st.tabs(self.sources)
        for i, tab in enumerate(tabs):
            with tab:
                # 📦 Display Atlas Version
                version = self.repo.fetch_version(self.sources[i])
                st.subheader(f"📦 Atlas Version: {version}")
                st.divider()

                df = self.repo.fetch_logs(self.sources[i], start_date, selected_types, unique_only)
                if not df.empty:
                    c1, c2, c3 = st.columns(3)
                    c1.metric("Errors", len(df[df['type'].str.contains('Error', case=False, na=False)]))
                    c2.metric("Warnings", len(df[df['type'].str.contains('Warning', case=False, na=False)]))
                    c3.metric("UI Pop-Ups", len(df[df['type'].str.contains('UI', case=False, na=False)]))

                    fig = px.bar(df.groupby(['service', 'type']).size().reset_index(name='count'),
                                 x='service', y='count', color='type', barmode='group')
                    st.plotly_chart(fig, use_container_width=True)

                    st.subheader("All Events")
                    # Using dataframe with height allows scrolling through full messages
                    st.dataframe(df[['timestamp', 'service', 'type','message_hash', 'message']], use_container_width=True)

                    st.subheader("📝 Drill-Down")
                    for _, row in df.head(10).iterrows():
                        with st.expander(f"[{row['timestamp']}] {row['type']} - {row['service']}"):
                            st.code(row['message'])
                else:
                    st.info("No logs found for this timeframe.")

        time.sleep(10)
        st.rerun()


if __name__ == "__main__":
    AtlasDashboard().run()
