"""Tareas en segundo plano para la interfaz web.

Tres colas: ``gpu`` (generaciones, voces, pruebas, conversiones, métricas: una cada vez,
porque comparten la memoria unificada), ``io`` (descargas y entornos) y ``cpu`` (exportaciones).

2.1: las colas son listas ordenadas: los trabajos que aún esperan se pueden subir, bajar o poner
los primeros desde la pestaña «Cola» (el que está en marcha no se interrumpe).
"""

from __future__ import annotations

import collections
import copy
import itertools
import threading
import time
import traceback
from dataclasses import dataclass, field
from typing import Any, Callable

TaskFn = Callable[["Task"], Any]


@dataclass
class Task:
    id: str
    kind: str
    title: str
    lane: str
    fn: TaskFn
    state: str = "queued"  # queued | running | done | error | cancelled
    progress: dict = field(default_factory=dict)
    message: str = ""
    result: Any = None
    error: str | None = None
    created_at: float = field(default_factory=time.time)
    started_at: float | None = None
    finished_at: float | None = None
    meta: dict = field(default_factory=dict)  # datos fijos de la tarea (p. ej. workflow i2v/flf)
    cancel: threading.Event = field(default_factory=threading.Event)
    log: collections.deque = field(default_factory=lambda: collections.deque(maxlen=500))
    # El hilo de trabajo escribe y el servidor lee a la vez: todo acceso pasa por este cerrojo.
    _mu: threading.RLock = field(default_factory=threading.RLock, repr=False)

    def update(self, **kw: Any) -> None:
        with self._mu:
            msg = kw.pop("message", None)
            if msg:
                self.message = msg
            line = kw.pop("line", None)
            if line:
                self.progress["line"] = line  # última línea del motor, visible en el estudio
            entry = kw.pop("log", None) or line
            if entry:
                self.log.append(entry)
            self.progress.update({k: v for k, v in kw.items() if k not in ("trace",)})
            if "trace" in kw:
                self.result = kw["trace"]

    def append_log(self, text: str) -> None:
        with self._mu:
            self.log.append(text)

    def as_dict(self, with_log: int = 40) -> dict:
        with self._mu:  # copias: FastAPI serializa fuera del cerrojo
            return copy.deepcopy(self._as_dict_unlocked(with_log))

    def _as_dict_unlocked(self, with_log: int) -> dict:
        return {
            "id": self.id, "kind": self.kind, "title": self.title, "lane": self.lane, "state": self.state,
            "meta": self.meta,
            "progress": self.progress, "message": self.message, "error": self.error,
            "result": self.result if self.state == "done" else None,
            "created_at": self.created_at, "started_at": self.started_at, "finished_at": self.finished_at,
            "log": list(self.log)[-with_log:] if with_log else [],
        }


class TaskManager:
    def __init__(self) -> None:
        self._tasks: dict[str, Task] = {}
        self._queues: dict[str, list[Task]] = {"gpu": [], "io": [], "cpu": []}  # cpu: exportaciones
        self._cv = threading.Condition(threading.RLock())
        self._ids = itertools.count(1)
        self._lock = threading.RLock()
        for lane in self._queues:
            threading.Thread(target=self._worker, args=(lane,), name=f"ascv2-{lane}", daemon=True).start()

    def submit(self, kind: str, title: str, fn: TaskFn, lane: str = "gpu", meta: dict | None = None) -> Task:
        with self._lock:
            tid = f"{kind}-{next(self._ids)}-{int(time.time())}"
            t = Task(id=tid, kind=kind, title=title, lane=lane, fn=fn, meta=dict(meta or {}))
            self._tasks[tid] = t
        with self._cv:
            self._queues[lane].append(t)
            self._cv.notify_all()
        return t

    def pending(self, lane: str = "gpu") -> list[Task]:
        """Trabajos que esperan en una cola, en el orden en que se ejecutarán."""
        with self._cv:
            return [t for t in self._queues[lane] if t.state == "queued"]

    def move(self, tid: str, where: str) -> bool:
        """Reordena un trabajo en espera: ``up`` | ``down`` | ``first`` | ``last``."""
        with self._cv:
            for q in self._queues.values():
                if any(t.id == tid for t in q):
                    waiting = [t for t in q if t.state == "queued"]
                    t = next(x for x in q if x.id == tid)
                    if t.state != "queued":
                        return False
                    i = waiting.index(t)
                    j = {"up": i - 1, "down": i + 1, "first": 0, "last": len(waiting) - 1}.get(where, i)
                    j = max(0, min(j, len(waiting) - 1))
                    waiting.insert(j, waiting.pop(i))
                    q[:] = waiting
                    return True
        return False

    def get(self, tid: str) -> Task | None:
        return self._tasks.get(tid)

    def list(self, kind: str | None = None) -> list[Task]:
        with self._lock:
            vals = list(self._tasks.values())
        ts = sorted(vals, key=lambda t: t.created_at, reverse=True)
        return [t for t in ts if kind is None or t.kind == kind]

    def active(self, kind: str | None = None) -> list[Task]:
        return [t for t in self.list(kind) if t.state in ("queued", "running")]

    def cancel(self, tid: str) -> bool:
        t = self._tasks.get(tid)
        if not t or t.state not in ("queued", "running"):
            return False
        t.cancel.set()
        if t.state == "queued":
            t.state = "cancelled"
            t.finished_at = time.time()
        return True

    def _worker(self, lane: str) -> None:
        q = self._queues[lane]
        while True:
            with self._cv:
                while not q:
                    self._cv.wait()
                t: Task = q.pop(0)
            if t.state == "cancelled":
                continue
            t.state = "running"
            t.started_at = time.time()
            try:
                res = t.fn(t)
                if t.cancel.is_set():
                    t.state = "cancelled"
                else:
                    if res is not None:
                        t.result = res
                    t.state = "done"
            except Exception as e:  # se informa en la interfaz
                if t.cancel.is_set():
                    t.state = "cancelled"
                    t.error = None
                else:
                    t.state = "error"
                    t.error = str(e) or e.__class__.__name__
                    t.append_log(traceback.format_exc()[-2000:])
            finally:
                t.finished_at = time.time()
                self._prune()

    def _prune(self, keep: int = 200) -> None:
        with self._lock:
            done = [t for t in self.list() if t.state not in ("queued", "running")]
            for t in done[keep:]:
                self._tasks.pop(t.id, None)


MANAGER: TaskManager | None = None


def manager() -> TaskManager:
    global MANAGER
    if MANAGER is None:
        MANAGER = TaskManager()
    return MANAGER
