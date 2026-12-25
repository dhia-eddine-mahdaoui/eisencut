"""Things that take long to make and much room to keep: models, graphics contexts, open decoders. They stay while they are in use and go when nobody has asked for some time."""
from __future__ import annotations
import threading, time

_held: dict = {}; _c = threading.Condition(); _on = False; _next = 0.


def hold(name, drop, seconds=90.) -> None:
    """Call this on every use. `drop` runs once nobody has done so for `seconds`; when it returns False it is asked again later."""
    global _on
    with _c:
        at = time.monotonic() + seconds; _held[name] = (at, seconds, drop)
        if not _on: _on = True; threading.Thread(target=_watch, daemon=True, name="eisencut-idle").start()
        elif at < _next: _c.notify()


def _watch():
    """Sleeps until the next thing is due, and ends when nothing is held, so an unused program has no thread that wakes up."""
    global _on, _next
    while True:
        with _c:
            if not _held: _on = False; return
            now = time.monotonic(); due = [(k, *v) for k, v in _held.items() if v[0] <= now]
            for k, *_ in due: del _held[k]
            if not due: _next = min(v[0] for v in _held.values()); _c.wait(_next - now); continue
        for k, _, s, drop in due:
            try: again = drop() is False
            except Exception: again = False
            if again:
                with _c: _held.setdefault(k, (time.monotonic() + s, s, drop))
