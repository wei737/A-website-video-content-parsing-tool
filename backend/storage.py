import json
import re
import shutil
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from threading import RLock
from uuid import uuid4

from . import config
from .models import TaskDetail, TaskLogItem, TaskSummaryItem

_lock = RLock()
JSON_FIELDS = {"meta", "options", "logs", "transcript", "keyframes", "chapters", "keywords"}


def now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def connection():
    with _lock, closing(sqlite3.connect(config.DATA_DIR / "history.db")) as db, db:
        db.row_factory = sqlite3.Row
        yield db


def init_db():
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    with connection() as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("""CREATE TABLE IF NOT EXISTS tasks (
            id TEXT PRIMARY KEY, platform TEXT DEFAULT 'bilibili', bvid TEXT, page INTEGER, url TEXT, title TEXT,
            uploader TEXT, duration INTEGER, cover_url TEXT, cover_proxy_url TEXT,
            status TEXT, progress INTEGER, stage TEXT, error TEXT,
            transcript_source TEXT, detail_level TEXT, has_vision INTEGER, tldr TEXT,
            options_json TEXT, meta_json TEXT, logs_json TEXT, transcript_json TEXT,
            keyframes_json TEXT, chapters_json TEXT, keywords_json TEXT,
            summary_md TEXT, created_at TEXT, updated_at TEXT)""")
        if "platform" not in {row["name"] for row in db.execute("PRAGMA table_info(tasks)")}:
            db.execute("ALTER TABLE tasks ADD COLUMN platform TEXT DEFAULT 'bilibili'")
        db.execute("CREATE INDEX IF NOT EXISTS cache ON tasks(bvid,page,detail_level,status)")
        db.execute("""UPDATE tasks SET status='failed', stage='failed',
            error='服务重启，任务已中断', updated_at=? WHERE status IN ('queued','running')""", (now(),))


def get_task_dir(task_id):
    if not re.fullmatch("[a-f0-9]{12}", task_id):
        raise ValueError("无效任务 ID")
    return config.DATA_DIR / "tasks" / task_id


def get_frames_dir(task_id):
    return get_task_dir(task_id) / "frames"


def encode(task):
    row = task.model_dump()
    row["cover_url"] = task.meta.cover_url
    for name in JSON_FIELDS:
        row[name + "_json"] = json.dumps(row.pop(name), ensure_ascii=False)
    return row


def create_task(meta, options):
    stamp = now()
    task = TaskDetail(id=uuid4().hex[:12], meta=meta, options=options,
                      detail_level=options.detail_level, created_at=stamp, updated_at=stamp,
                      **meta.model_dump(include=set(TaskSummaryItem.model_fields)))
    row = encode(task)
    with connection() as db:
        db.execute(f"INSERT INTO tasks ({','.join(row)}) VALUES ({','.join('?' for _ in row)})",
                   tuple(row.values()))
    return task


def get_task(task_id):
    with connection() as db:
        row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    if row:
        data = dict(row)
        data["platform"] = data.get("platform") or "bilibili"
        for name in JSON_FIELDS:
            data[name] = json.loads(data.pop(name + "_json"))
        return TaskDetail.model_validate(data)


def update_task(task_id, **changes):
    with _lock:
        task = get_task(task_id)
        if not task:
            raise KeyError(task_id)
        if changes.keys() - (TaskDetail.model_fields.keys() - {"id", "created_at"}):
            raise ValueError("无效任务字段")
        changes["updated_at"] = now()
        updated = TaskDetail.model_validate({**dict(task), **changes})
        row = encode(updated)
        fields = [k + "_json" if k in JSON_FIELDS else k for k in changes]
        with connection() as db:
            db.execute("UPDATE tasks SET " + ",".join(f"{k}=?" for k in fields) + " WHERE id=?",
                       [row[k] for k in fields] + [task_id])
        return updated


def append_log(task_id, stage, progress, message, level="info", **changes):
    with _lock:
        item = TaskLogItem(stage=stage, progress=progress, message=message, level=level, timestamp=now())
        return update_task(task_id, stage=stage, progress=progress,
                           logs=[*get_task(task_id).logs, item], **changes)


def list_tasks():
    with connection() as db:
        columns = ",".join("coalesce(platform,'bilibili') AS platform" if k == "platform" else k
                           for k in TaskSummaryItem.model_fields)
        return [TaskSummaryItem(**row) for row in db.execute(
            f"SELECT {columns} FROM tasks ORDER BY created_at DESC")]


def find_cached_task(bvid, page, detail_level, enable_vision):
    with connection() as db:
        row = db.execute("""SELECT id FROM tasks WHERE bvid=? AND page=? AND detail_level=?
            AND status='completed' AND json_extract(options_json,'$.enable_vision')=?
            ORDER BY updated_at DESC LIMIT 1""", (bvid, page, detail_level, enable_vision)).fetchone()
    return get_task(row["id"]) if row else None


def delete_task(task_id):
    with connection() as db:
        if not db.execute("DELETE FROM tasks WHERE id=?", (task_id,)).rowcount:
            return False
        path = get_task_dir(task_id)
        if path.exists():
            shutil.rmtree(path)
    return True
