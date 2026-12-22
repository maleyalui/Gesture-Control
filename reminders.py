"""Interval reminders

Users wall- clock reminders. After sleep a reminder fires once, never a burst."""

class ReminderScheduler:
    def __init__(self, items, enabled=True, now=0.0):
        self.items = items
        self.enabled = enabled
        self._next = {}

        for it in items:
            if it["enabled"]:
                self._next[it["id"]] = now + it["minutes"] * 60
    
    def _find(self, rid):
        for it in self.items:
            if it["id"] == rid:
                return it
        return None

    def set_item(self, rid, on: bool, now: float):
        it = self._find(rid)

        if not it:
            return
        it["enabled"] = on

        if on:
            self._next[rid] = now + it["minutes"] * 60
        else:
            self._next.pop(rid, None)

    def set_master(self, on: bool, now: float):
        self.enabled = on
        if on:  # restarts every enabled timer so nothing fires instantly
            for it in self.items:
                if it["enabled"]:
                    self._next[it["id"]] = now + it["minutes"] * 60

    def due(self, now: float, quiet: bool = False):
        """Labels taht should be shown now."""
        if not self.enabled or quiet:
            return []
        fired = []
        for it in self.items:
            if not it["enabled"]:
                continue
            nxt = self._next.get(it["id"])

            if nxt is None:
                self._next[it["id"]] = now + it["minutes"] * 60
            elif now >= nxt:
                fired.append(it["label"])
                self._next[it["id"]] = now + it["minutes"] * 60
        return fired

