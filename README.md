# 📊 Atlas Live Log Statistics Monitor

A real-time log monitoring solution designed to tail, parse, and visualize Teradyne Atlas log files (`.tLog`) from multiple network sources.

## 🚀 Overview

This system consists of two main components:
1.  **Backend Parser (`logParser.py`):** Continuously monitors folders on network shares (Skeleton and Wheatley logs). It extracts "Error" and "Warning" types, generates a unique MD5 hash for de-duplication, and stores them in a local SQLite database.
2.  **Live Dashboard (`live_dashboard.py`):** A web-based interface built with Streamlit to visualize trends, filter by date/type, and inspect full error messages.

## 🛠️ Features

-   **Real-time Tail:** Monitors live file writes without re-reading the entire file.
-   **Multi-Source Support:** Monitors multiple network paths simultaneously.
-   **Intelligent Deduplication:** Uses MD5 hashing to identify and collapse duplicate error messages.
-   **Interactive Visuals:** Real-time bar charts showing incident frequency by service.
-   **Advanced Filtering:** Filter by Date Range, Log Type, or unique occurrences via the sidebar.

## 📂 Project Structure

```text
├── logParser.py          # Background service (The "Worker")
├── live_dashboard.py     # Streamlit web app (The "UI")
├── log_statistics.db     # SQLite database (Generated automatically)
├── requirements.txt      # Python dependencies
└── README.md             # Project documentation

