import streamlit as st
import sqlite3
import pandas as pd
import plotly.express as px
from datetime import datetime, timedelta
import pytz
import time


class LogRepository:
    def __init__(self, db_path="log_statistics.db"):
        self.db_path = db_path

    def fetch_logs(self, source_name, start_date, selected_types, selected_services, unique_only=False):
        try:
            with sqlite3.connect(self.db_path, timeout=10) as conn:
                cols = "MAX(timestamp) as timestamp, service, type, message, message_hash" if unique_only else "*"
                grp = "GROUP BY message_hash" if unique_only else ""

                # Dynamically generate placeholders for IN clauses
                type_placeholders = ','.join(['LOWER(?)'] * len(selected_types))
                svc_placeholders = ','.join(['?'] * len(selected_services))

                query = f"""SELECT {cols} FROM logs WHERE source_path=? 
                            AND LOWER(type) IN ({type_placeholders}) 
                            AND service IN ({svc_placeholders})
                            AND date(timestamp) >= ? {grp} ORDER BY timestamp DESC"""

                params = [source_name] + [t.lower() for t in selected_types] + selected_services + [str(start_date)]
                return pd.read_sql_query(query, conn, params=params)
        except Exception as e:
            st.error(f"Error fetching logs: {e}")
            return pd.DataFrame()

    def fetch_device(self, source_name):
        try:
            with sqlite3.connect(self.db_path, timeout=10) as conn:
                dut = conn.execute("SELECT value FROM metadata WHERE key = ?", (f"product_{source_name}",)).fetchone()
                return dut[0] if dut else "Not Detected Yet"
        except:
            return "N/A"

    def fetch_version(self, source_name):
        try:
            with sqlite3.connect(self.db_path) as conn:
                res = conn.execute("SELECT value FROM metadata WHERE key = ?", (f"version_{source_name}",)).fetchone()
                return res[0] if res else "Not Detected Yet"
        except:
            return "N/A"

    def get_all_services(self):
        """Helper to get unique services for the filter dropdown."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                df = pd.read_sql_query("SELECT DISTINCT service FROM logs", conn)
                return df['service'].tolist()
        except:
            return []


class AtlasDashboard:
    def __init__(self):
        st.set_page_config(page_title="Atlas Log Monitor", layout="wide")
        self.repo = LogRepository()
        self.sources = ["Skeleton_Logs", "Wheatley_Logs"]

    def run(self):
        st.title("Atlas Live Log Statistics")

        # Live timer
        eastern = pytz.timezone('US/Eastern')
        now_eastern = datetime.now(eastern)
        st.write(now_eastern.strftime("%Y-%m-%d %H:%M:%S"), "Eastern Time")
        st.subheader("Log Statistics")

        # Sidebar Controls
        st.sidebar.title("Controls")

        # Timeframe Filter
        tf = st.sidebar.selectbox("Timeframe", ["Last 24 Hours", "Last 7 Days", "Last 30 Days"])
        days = {"Last 24 Hours": 1, "Last 7 Days": 7, "Last 30 Days": 30}
        start_date = (datetime.now() - timedelta(days=days[tf])).date()

        # Type Filter
        all_types = ["Error", "Warning", "UI Error Pop-Up"]
        selected_types = st.sidebar.multiselect("Filter by Type", all_types, default=all_types)

        # Service Filter (Dynamic)
        available_services = self.repo.get_all_services()
        selected_services = st.sidebar.multiselect(
            "Filter by Service",
            options=available_services,
            default=available_services
        )

        unique_only = st.sidebar.toggle("Unique Errors Only", value=False)

        # Main Content Tabs
        tabs = st.tabs(self.sources)
        for i, tab in enumerate(tabs):
            with tab:
                version = self.repo.fetch_version(self.sources[i])
                device = self.repo.fetch_device(self.sources[i])
                st.subheader(f"Atlas Version: {version}")
                st.subheader(f"Device: {device}")
                st.divider()


                # Fetch and filter data
                df = self.repo.fetch_logs(self.sources[i], start_date, selected_types, selected_services, unique_only)

                if not df.empty:
                    # Summary Metrics
                    c1, c2, c3 = st.columns(3)
                    c1.metric("Errors", len(df[df['type'].str.contains('Error', case=False, na=False)]))
                    c2.metric("Warnings", len(df[df['type'].str.contains('Warning', case=False, na=False)]))
                    c3.metric("UI Pop-Ups", len(df[df['type'].str.contains('UI', case=False, na=False)]))

                    # Chart
                    fig = px.bar(df.groupby(['service', 'type']).size().reset_index(name='count'),
                                 x='service', y='count', color='type', barmode='group')
                    st.plotly_chart(fig, use_container_width=True)

                    # Full data table
                    st.subheader("All Events")
                    st.dataframe(df[['timestamp', 'service', 'type', 'message']],
                                 use_container_width = True )

                    # Detailed Drill-Down
                    st.subheader("Drill-Down (Top 10)")
                    for _, row in df.head(10).iterrows():
                        with st.expander(f"[{row['timestamp']}] {row['type']} - {row['service']}"):
                            st.code(row['message'])
                else:
                    st.info("No logs found matching the selected filters.")

        # Auto-refresh every 10 seconds
        time.sleep(10)
        st.rerun()


if __name__ == "__main__":
    AtlasDashboard().run()
