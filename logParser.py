import os
import time
import sqlite3
import re
import hashlib
import logging
import requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from collections import Counter, defaultdict

# --- CONFIGURATION ---
CONFIG = {
    "WEBHOOK_URL": "https://defaulteae846e4996d4b4783b95f5937d358.fe.environment.api.powerplatform.com:443/powerautomate/automations/direct/workflows/5848fe70b71b45d1a1bbfda7678749c4/triggers/manual/paths/invoke?api-version=1&sp=%2Ftriggers%2Fmanual%2Frun&sv=1.0&sig=odFSe7rgCk7_WwBtE8Kn-CBd8O3NgztNmyCoptMSVYA",
    "LOG_SOURCES": {
        "Skeleton_Logs": r"\\Pbody\C$\Teradyne\Atlas\TempLog",
        "Wheatley_Logs": r"\\wheatley\C$\Teradyne\Atlas\TempLog"
    },
    "DB_NAME": "log_statistics.db",
    "RETENTION_DAYS": 7
}

logging.basicConfig(filename='parser_errors.log', level=logging.ERROR)



class DatabaseManager:
    def __init__(self, db_name, retention_days):
        self.db_name = db_name
        self.retention_days = retention_days
        self._initialize_db()

    def _initialize_db(self):
        # Log table for errors and UI pop-ups
        self.execute('''CREATE TABLE IF NOT EXISTS logs
                        (
                            id
                            INTEGER
                            PRIMARY
                            KEY
                            AUTOINCREMENT,
                            source_path
                            TEXT,
                            service
                            TEXT,
                            type
                            TEXT,
                            message
                            TEXT,
                            message_hash
                            TEXT,
                            timestamp
                            DATETIME
                            DEFAULT
                            CURRENT_TIMESTAMP
                        )''')
        # Metadata table for Version tracking
        self.execute('''CREATE TABLE IF NOT EXISTS metadata
                        (
                            key
                            TEXT
                            PRIMARY
                            KEY,
                            value
                            TEXT
                        )''')

    def execute(self, query, params=()):
        try:
            with sqlite3.connect(self.db_name, timeout=20) as conn:
                cursor = conn.execute(query, params)
                conn.commit()
                return cursor
        except sqlite3.Error as e:
            logging.error(f"Database error: {e}")
            return None

    def cleanup_old_logs(self):
        threshold = (datetime.now() - timedelta(days=self.retention_days)).strftime('%Y-%m-%d %H:%M:%S')
        print(f" [!] Retention Policy: Deleting logs older than {threshold}")
        self.execute("DELETE FROM logs WHERE timestamp < ?", (threshold,))
        self.execute("VACUUM")


class AlertManager:
    def __init__(self, webhook_url):
        self.webhook_url = webhook_url

    def send_ui_alert(self, source_name, service, message):
        if not self.webhook_url: return
        is_skeleton = "Skeleton" in source_name
        header_text = "💀 SKELETON: UI Pop-Up Detected" if is_skeleton else "⚠️ UI Pop-Up Detected"

        payload = {
            "type": "message",
            "attachments": [{
                "contentType": "application/vnd.microsoft.card.adaptive",
                "content": {
                    "type": "AdaptiveCard", "version": "1.4",
                    "body": [
                        {"type": "TextBlock", "text": header_text, "weight": "Bolder", "size": "Large",
                         "color": "Attention"},
                        {"type": "FactSet", "facts": [
                            {"title": "Source:", "value": source_name},
                            {"title": "Service:", "value": service},
                            {"title": "Time:", "value": datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
                        ]},
                        {"type": "TextBlock", "text": f"**Message:**\n{message}", "wrap": True, "fontType": "Monospace"}
                    ],
                    "$schema": "http://adaptivecards.io"
                }
            }]
        }
        try:
            requests.post(self.webhook_url, json=payload, timeout=5)
        except Exception as e:
            logging.error(f"Teams Alert Failed: {e}")


class LogParser:
    def __init__(self, db_manager, alert_manager, sources):
        self.db = db_manager
        self.alerts = alert_manager
        self.sources = sources
        self.file_pointers = {}
        self.buffers = {}
        self.last_cleanup_time = time.time()

    def parse_entry(self, source_name, service, entry_text):
        # 1. Version Detection
        version_match = re.search(r'Teradyne\.Slt\.Common,\s*Version=([\d\.]+)', entry_text, re.I)
        if version_match:
            version_str = version_match.group(1)
            self.db.execute("INSERT OR REPLACE INTO metadata (key, value) VALUES (?, ?)",
                            (f"version_{source_name}", version_str))
            print(f" [!] Version Found for {source_name}: {version_str}")

        log_type, clean_msg = None, ""

        # 2. UI Format: "Type": "bool", "Message"
        bool_ui_match = re.search(r'"Type":\s*"bool",\s*"Message":?\s*(.*)', entry_text, re.I)
        if bool_ui_match:
            log_type = "UI Error Pop-Up"
            clean_msg = re.sub(r'</?Msg>', '', bool_ui_match.group(1)).strip()

        # 3. UI Format: MethodName="RaiseMessageBoxOnError"
        elif 'MethodName="RaiseMessageBoxOnError"' in entry_text:
            log_type = "UI Error Pop-Up"
            msg_match = re.search(r'<Msg>(.*?)</Msg>', entry_text, re.DOTALL | re.I)
            clean_msg = msg_match.group(1).strip() if msg_match else "UI Action Detected"

        # 4. Standard Errors
        else:
            type_match = re.search(r'Type=["\'](Error|Warning)["\']', entry_text, re.I)
            if type_match:
                log_type = type_match.group(1).capitalize()
                msg_match = re.search(r'<Msg>(.*?)</Msg>', entry_text, re.DOTALL | re.I)
                clean_msg = msg_match.group(1).strip() if msg_match else "Log Entry"

        if log_type and clean_msg:
            msg_hash = hashlib.md5(clean_msg.encode('utf-8')).hexdigest()
            query = "INSERT INTO logs (source_path, service, type, message, message_hash) VALUES (?, ?, ?, ?, ?)"
            if self.db.execute(query, (source_name, service, log_type, clean_msg, msg_hash)):
                print(f" [+] Recorded {log_type} from {service}")
                if log_type == "UI Error Pop-Up":
                    self.alerts.send_ui_alert(source_name, service, clean_msg)

        # 5. Device Detection
        device_match = re.search(r'Product:\s*(\S+)', entry_text, re.I)

        if device_match:
            device_str = device_match.group(1).strip()
            self.db.execute("INSERT OR REPLACE INTO metadata (key, value) VALUES (?, ?)",
                            (f"product_{source_name}", device_str))
            print(f" [!] Product Found for {source_name}: {device_str}")
        else:
            print(f" [?] Debug: Pattern not found in entry_text.")

    def run(self):
        print("--- Parser Running (Version Detection Enabled) ---")
        self.db.cleanup_old_logs()
        while True:
            if time.time() - self.last_cleanup_time > 86400:
                self.db.cleanup_old_logs()
                self.last_cleanup_time = time.time()

            for source_name, base_path in self.sources.items():
                if not os.path.exists(base_path): continue
                try:
                    for service in os.listdir(base_path):
                        s_path = os.path.join(base_path, service)
                        if not os.path.isdir(s_path): continue
                        logs = [f for f in os.listdir(s_path) if f.endswith('.tLog')]
                        if not logs: continue
                        latest = os.path.join(s_path, sorted(logs)[-1])
                        if latest not in self.file_pointers: self.file_pointers[latest], self.buffers[latest] = 0, ""

                        if os.path.getsize(latest) > self.file_pointers[latest]:
                            with open(latest, 'r', errors='ignore') as f:
                                f.seek(self.file_pointers[latest])
                                self.buffers[latest] += f.read()
                                self.file_pointers[latest] = f.tell()
                                if "</LogEntry>" in self.buffers[latest]:
                                    parts = self.buffers[latest].split("</LogEntry>")
                                    self.buffers[latest] = parts.pop()
                                    for p in parts: self.parse_entry(source_name, service, p + "</LogEntry>")
                except Exception:
                    continue
            time.sleep(2)


if __name__ == "__main__":
    db_m = DatabaseManager(CONFIG["DB_NAME"], CONFIG["RETENTION_DAYS"])
    al_m = AlertManager(CONFIG["WEBHOOK_URL"])
    p_engine = LogParser(db_m, al_m, CONFIG["LOG_SOURCES"])
    p_engine.run()
