"""SQLite 本地存储：项目、历史记录、收藏。"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from pathlib import Path

DATA = Path(os.environ.get("CONTROLLAB_DATA") or Path(__file__).resolve().parents[2] / "data")
_lock = threading.Lock()
_conn: sqlite3.Connection | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, data TEXT NOT NULL, created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, data TEXT NOT NULL, updated REAL);
CREATE TABLE IF NOT EXISTS systems(id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, title TEXT, sig TEXT NOT NULL, data TEXT NOT NULL, updated REAL, UNIQUE(kind, sig));
CREATE TABLE IF NOT EXISTS snapshots(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, data TEXT NOT NULL, updated REAL);
"""
SNAP_GAP = 180  # 自动保存时，历史版本之间的最小间隔（秒）
SNAP_MAX = 60


def conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        DATA.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(DATA / "controllab.db", check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.executescript(SCHEMA)
    return _conn


def run(sql: str, args=(), one=False, write=False):
    with _lock:
        c = conn()
        cur = c.execute(sql, args)
        if write:
            c.commit()
            return cur.lastrowid if sql.lstrip().upper().startswith("INSERT") else cur.rowcount
        rows = [dict(r) for r in cur.fetchall()]
    return (rows[0] if rows else None) if one else rows


def save_project(name: str, data: dict, pid: int | None) -> int:
    now, js = time.time(), json.dumps(data, ensure_ascii=False)
    if pid and run("UPDATE projects SET name=?, data=?, updated=? WHERE id=?", (name, js, now, pid), write=True):
        return pid
    return run("INSERT INTO projects(name,data,created,updated) VALUES(?,?,?,?)", (name, js, now, now), write=True)


def add_system(kind: str, title: str, data: dict) -> None:
    sig = json.dumps({k: data.get(k) for k in ("mode", "expr", "num", "den", "zeros", "poles", "gain", "h")}, sort_keys=True, ensure_ascii=False)
    run("INSERT INTO systems(kind,title,sig,data,updated) VALUES(?,?,?,?,?) ON CONFLICT(kind,sig) DO UPDATE SET data=excluded.data, title=excluded.title, updated=excluded.updated",
        (kind, title, sig, json.dumps(data, ensure_ascii=False), time.time()), write=True)
    if kind == "history":
        run("DELETE FROM systems WHERE kind='history' AND id NOT IN (SELECT id FROM systems WHERE kind='history' ORDER BY updated DESC LIMIT 60)", write=True)


def snapshot(name: str, data: dict) -> None:
    """自动保存的同时按时间间隔留存历史版本，供误操作后恢复。"""
    js = json.dumps(data, ensure_ascii=False, sort_keys=True)
    last = run("SELECT data, updated FROM snapshots ORDER BY id DESC LIMIT 1", one=True)
    if last and (last["data"] == js or time.time() - last["updated"] < SNAP_GAP):
        return
    run("INSERT INTO snapshots(name,data,updated) VALUES(?,?,?)", (name, js, time.time()), write=True)
    run("DELETE FROM snapshots WHERE id NOT IN (SELECT id FROM snapshots ORDER BY id DESC LIMIT ?)", (SNAP_MAX,), write=True)
