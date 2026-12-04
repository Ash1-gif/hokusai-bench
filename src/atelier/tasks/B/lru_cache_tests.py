"""Hidden tests for code.lru_cache. Prints one line: RESULT {"passed": n, "total": m, "failures": [...]}"""
import json
import os
import sys
import threading
import traceback

results = []


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def case(fn):
    try:
        fn()
        results.append((fn.__name__, None))
    except BaseException as exc:  # noqa: BLE001
        results.append((fn.__name__, f"{type(exc).__name__}: {exc}"[:120]))
    return fn


try:
    from solution import TTLLRUCache
except BaseException as exc:  # noqa: BLE001
    print("RESULT " + json.dumps({"passed": 0, "total": 10,
                                  "failures": [f"Import: {type(exc).__name__}: {exc}"[:150]]}))
    sys.stdout.flush()
    os._exit(0)


@case
def put_get():
    c = TTLLRUCache(2, 10)
    c.put("a", 1)
    assert c.get("a") == 1


@case
def missing_default():
    c = TTLLRUCache(2, 10)
    assert c.get("x") is None
    assert c.get("x", 5) == 5


@case
def lru_eviction():
    c = TTLLRUCache(2, 10)
    c.put("a", 1)
    c.put("b", 2)
    c.get("a")
    c.put("c", 3)
    assert c.get("b") is None and c.get("a") == 1 and c.get("c") == 3


@case
def overwrite_refreshes():
    c = TTLLRUCache(2, 10)
    c.put("a", 1)
    c.put("b", 2)
    c.put("a", 9)
    c.put("c", 3)
    assert c.get("a") == 9 and c.get("b") is None


@case
def ttl_expiry():
    clock = Clock()
    c = TTLLRUCache(3, 5, clock=clock)
    c.put("a", 1)
    clock.t += 4.9
    assert c.get("a") == 1
    clock.t += 0.1
    assert c.get("a") is None


@case
def ttl_reset_on_put():
    clock = Clock()
    c = TTLLRUCache(3, 5, clock=clock)
    c.put("a", 1)
    clock.t += 4
    c.put("a", 2)
    clock.t += 4
    assert c.get("a") == 2


@case
def len_ignores_expired():
    clock = Clock()
    c = TTLLRUCache(3, 5, clock=clock)
    c.put("a", 1)
    c.put("b", 2)
    clock.t += 6
    c.put("c", 3)
    assert len(c) == 1


@case
def delete_works():
    c = TTLLRUCache(2, 10)
    c.put("a", 1)
    assert c.delete("a") is True
    assert c.delete("a") is False
    assert c.get("a") is None


@case
def invalid_args():
    for args in ((0, 1), (2, 0)):
        try:
            TTLLRUCache(*args)
        except ValueError:
            continue
        raise AssertionError(f"kein ValueError für {args}")


@case
def thread_safety():
    c = TTLLRUCache(50, 100)
    errors = []

    def worker(n):
        try:
            for i in range(2000):
                k = (n * 7 + i) % 120
                c.put(k, i)
                c.get((k + 3) % 120)
                if i % 50 == 0:
                    c.delete((k + 5) % 120)
                    len(c)
        except BaseException as exc:  # noqa: BLE001
            errors.append(repr(exc))

    threads = [threading.Thread(target=worker, args=(n,), daemon=True) for n in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    assert not any(t.is_alive() for t in threads), "Threads hängen (Deadlock?)"
    assert not errors, errors[0]
    assert len(c) <= 50, f"len {len(c)} > capacity"


failures = [f"{name}: {err}" for name, err in results if err]
print("RESULT " + json.dumps({"passed": sum(1 for _, e in results if e is None),
                              "total": len(results), "failures": failures}))
sys.stdout.flush()
os._exit(0)
