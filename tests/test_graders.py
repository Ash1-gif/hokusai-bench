from pathlib import Path

from atelier.graders import Outcome, get_grader
from atelier.tasks import load_tasks

TASKS = {t.id: t for t in load_tasks()}

LRU = '''
import threading, time
from collections import OrderedDict

class TTLLRUCache:
    def __init__(self, capacity, ttl, clock=time.monotonic):
        if capacity < 1 or ttl <= 0:
            raise ValueError("bad")
        self.capacity, self.ttl, self.clock = capacity, ttl, clock
        self.data = OrderedDict()
        self.lock = threading.Lock()

    def _expired(self, ts):
        return self.clock() - ts >= self.ttl

    def get(self, key, default=None):
        with self.lock:
            item = self.data.get(key)
            if item is None:
                return default
            value, ts = item
            if self._expired(ts):
                del self.data[key]
                return default
            self.data.move_to_end(key)
            return value

    def put(self, key, value):
        with self.lock:
            self.data[key] = (value, self.clock())
            self.data.move_to_end(key)
            while len(self.data) > self.capacity:
                self.data.popitem(last=False)

    def delete(self, key):
        with self.lock:
            return self.data.pop(key, None) is not None

    def __len__(self):
        with self.lock:
            return sum(1 for _, ts in self.data.values() if not self._expired(ts))
'''


def grade(task_id, **kw):
    task = TASKS[task_id]
    return get_grader(task)(task, Outcome(**kw))


def test_numbers():
    assert grade("logic.type_damage", content="Rechnung...\nANTWORT: 20/60").score == 100
    g = grade("logic.type_damage", content="ANTWORT: 80/15")
    assert g.score == 0 and not g.passed
    assert grade("logic.type_damage", content="Also 20 und dann 60").score == 80


def test_json_schema():
    ok = '{"monsters":[' + ",".join(
        f'{{"name":"M{i}","type":"wasser","hp":50,"attacks":[{{"name":"A","damage":10}}]}}' for i in range(3)) + "]}"
    assert grade("json.monsters", content=f"```json\n{ok}\n```").score == 100
    assert grade("json.monsters", content='{"monsters": []}').score == 40
    assert grade("json.monsters", content="kein json").score == 0


def test_code_hidden_tests():
    g = grade("code.lru_cache", content=f"```python\n{LRU}\n```")
    assert g.score == 100, g.details
    broken = LRU.replace("self.data.move_to_end(key)\n            return value", "return value")
    g = grade("code.lru_cache", content=f"```python\n{broken}\n```")
    assert 0 < g.score < 100
    assert grade("code.lru_cache", content="nichts").score == 0


def test_keywords_and_contains():
    assert grade("vision.sprite_error", content="Dem Monster fehlt das rechte Auge.").passed
    assert not grade("vision.sprite_error", content="Sieht gut aus.").passed
    assert grade("longctx.needle_8k", content="7319-LUMEN").passed
