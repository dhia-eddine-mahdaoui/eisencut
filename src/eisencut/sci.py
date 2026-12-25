"""scipy, loaded when something is first computed with it. It takes two seconds and 400 MB to load, and most of the time nobody needs it."""
from __future__ import annotations
import importlib


class _Later:
    def __init__(self, name): self._name = name

    def __getattr__(self, k):
        if k.startswith("__"): raise AttributeError(k)
        v = getattr(importlib.import_module(self._name), k); setattr(self, k, v); return v


signal, ndimage = _Later("scipy.signal"), _Later("scipy.ndimage")
