import json
import threading

from history import append_record, read_last


def test_read_last_on_missing_file_returns_empty(tmp_path):
    assert read_last(5, tmp_path / "history.jsonl") == []


def test_append_and_read_last_newest_first(tmp_path):
    p = tmp_path / "history.jsonl"
    append_record({"raw": "第一筆", "refined": "一"}, p)
    append_record({"raw": "第二筆", "refined": "二"}, p)
    records = read_last(1, p)
    assert len(records) == 1
    assert records[0]["raw"] == "第二筆"
    assert "time" in records[0]


def test_read_last_limit_larger_than_file(tmp_path):
    p = tmp_path / "history.jsonl"
    append_record({"raw": "a"}, p)
    assert len(read_last(10, p)) == 1


def test_read_last_zero_or_negative_returns_empty(tmp_path):
    p = tmp_path / "history.jsonl"
    append_record({"raw": "a"}, p)
    assert read_last(0, p) == []
    assert read_last(-1, p) == []


def test_read_last_skips_corrupt_line(tmp_path):
    p = tmp_path / "history.jsonl"
    append_record({"raw": "好"}, p)
    with open(p, "a", encoding="utf-8") as f:
        f.write('{"raw": 壞掉\n')
    append_record({"raw": "新"}, p)
    records = read_last(10, p)
    assert [r["raw"] for r in records] == ["新", "好"]


def test_append_record_is_thread_safe(tmp_path):
    p = tmp_path / "history.jsonl"

    def worker(tag):
        for i in range(100):
            append_record({"raw": f"{tag}-{i}", "pad": "字" * 50}, p)

    threads = [threading.Thread(target=worker, args=(t,)) for t in ("a", "b")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    lines = p.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 200
    for line in lines:
        json.loads(line)
