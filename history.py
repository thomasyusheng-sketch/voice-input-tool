import json
import threading
from datetime import datetime
from pathlib import Path

from config import APP_DIR

HISTORY_PATH = APP_DIR / "history.jsonl"

_write_lock = threading.Lock()


def append_record(record, path=HISTORY_PATH):
    record = dict(record)
    record.setdefault("time", datetime.now().isoformat(timespec="seconds"))
    line = json.dumps(record, ensure_ascii=False) + "\n"
    with _write_lock:
        with open(path, "a", encoding="utf-8") as f:
            f.write(line)


def read_last(n, path=HISTORY_PATH):
    if n <= 0:
        return []
    p = Path(path)
    if not p.exists():
        return []
    records = []
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return list(reversed(records[-n:]))
