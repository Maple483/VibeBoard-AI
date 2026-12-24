from collections import OrderedDict
from threading import Lock
from time import monotonic


class SearchCache:
    def __init__(self, ttl=6 * 60 * 60, max_entries=96, clock=monotonic):
        self.ttl = ttl
        self.max_entries = max_entries
        self.clock = clock
        self.entries = OrderedDict()
        self.lock = Lock()

    def _prune(self):
        now = self.clock()
        for key, (expires, _) in list(self.entries.items()):
            if expires <= now:
                del self.entries[key]

    def prune(self):
        with self.lock:
            self._prune()

    def get_or_load(self, query, load):
        # Serializing cache misses also keeps concurrent requests for the same query
        # from spending quota twice or bypassing the provider cooldown.
        with self.lock:
            self._prune()
            if query in self.entries:
                self.entries.move_to_end(query)
                return self.entries[query][1]

            value = load()
            self.entries[query] = (self.clock() + self.ttl, value)
            if len(self.entries) > self.max_entries:
                self.entries.popitem(last=False)
            return value
