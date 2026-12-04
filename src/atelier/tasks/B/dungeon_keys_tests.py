"""Hidden tests for code.dungeon_keys. Prints one line: RESULT {"passed": n, "total": m, "failures": [...]}"""
import json
import os
import random
import sys
import time

results = []


def case(fn):
    try:
        fn()
        results.append((fn.__name__, None))
    except BaseException as exc:  # noqa: BLE001
        results.append((fn.__name__, f"{type(exc).__name__}: {exc}"[:120]))
    return fn


try:
    from solution import shortest_path
except BaseException as exc:  # noqa: BLE001
    print("RESULT " + json.dumps({"passed": 0, "total": 12,
                                  "failures": [f"Import: {type(exc).__name__}: {exc}"[:150]]}))
    sys.stdout.flush()
    os._exit(0)


def reference(grid):
    """Breadth-first search over (row, col, keys)."""
    from collections import deque
    h, w = len(grid), len(grid[0])
    start = next((r, c) for r in range(h) for c in range(w) if grid[r][c] == "S")
    seen = {(start[0], start[1], 0)}
    q = deque([(start[0], start[1], 0, 0)])
    while q:
        r, c, keys, d = q.popleft()
        if grid[r][c] == "E":
            return d
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nr, nc = r + dr, c + dc
            if not (0 <= nr < h and 0 <= nc < w):
                continue
            ch = grid[nr][nc]
            if ch == "#":
                continue
            if "A" <= ch <= "D" and not keys & (1 << (ord(ch) - 65)):
                continue
            nk = keys | (1 << (ord(ch) - 97)) if "a" <= ch <= "d" else keys
            if (nr, nc, nk) not in seen:
                seen.add((nr, nc, nk))
                q.append((nr, nc, nk, d + 1))
    return -1


@case
def straight_line():
    assert shortest_path(["S..E"]) == 3


@case
def around_wall():
    assert shortest_path(["S#E", ".#.", "..."]) == 6


@case
def unreachable():
    assert shortest_path(["S#E"]) == -1


@case
def door_needs_key():
    assert shortest_path(["SA.E"]) == -1
    assert shortest_path(["S.A.E", "#.###", "a...."]) == 10


@case
def key_detour():
    grid = ["a.S.A.E"]
    assert shortest_path(grid) == 8  # 2 to the key, 6 back to the exit


@case
def key_then_back():
    grid = ["#####",
            "#S.a#",
            "#.###",
            "#A..E",
            "#####"]
    assert shortest_path(grid) == reference(grid) == 9


@case
def two_doors_order():
    grid = ["S.b..A..",
            "######B#",
            "a......E"]
    assert shortest_path(grid) == reference(grid)


@case
def key_never_lost():
    grid = ["S.a.A.A.A.E"]
    assert shortest_path(grid) == 10


@case
def wrong_key():
    assert shortest_path(["SbA.E"]) == -1


@case
def bad_input():
    for bad in (["S..."], ["S.E.E"], ["SS.E"], ["S..", "E"]):
        try:
            shortest_path(bad)
        except ValueError:
            continue
        raise AssertionError(f"kein ValueError für {bad}")


@case
def random_mazes():
    rnd = random.Random(5)
    for _ in range(40):
        h, w = rnd.randint(3, 9), rnd.randint(3, 9)
        cells = [[rnd.choice("....#") for _ in range(w)] for _ in range(h)]
        free = [(r, c) for r in range(h) for c in range(w)]
        rnd.shuffle(free)
        (sr, sc), (er, ec) = free[0], free[1]
        cells[sr][sc], cells[er][ec] = "S", "E"
        for i, (r, c) in enumerate(free[2:6]):
            cells[r][c] = "abAB"[i]
        grid = ["".join(row) for row in cells]
        got, want = shortest_path(grid), reference(grid)
        assert got == want, f"{grid}: {got} statt {want}"


@case
def big_fast():
    rnd = random.Random(9)
    n = 80
    cells = [["." if rnd.random() > 0.22 else "#" for _ in range(n)] for _ in range(n)]
    cells[0][0], cells[n - 1][n - 1] = "S", "E"
    spots = [(rnd.randrange(n), rnd.randrange(n)) for _ in range(8)]
    for i, (r, c) in enumerate(spots):
        if (r, c) not in ((0, 0), (n - 1, n - 1)):
            cells[r][c] = "abcdABCD"[i]
    grid = ["".join(row) for row in cells]
    t0 = time.perf_counter()
    got = shortest_path(grid)
    took = time.perf_counter() - t0
    assert got == reference(grid), f"{got} statt {reference(grid)}"
    assert took < 1.0, f"{took:.2f} s"


failures = [f"{name}: {err}" for name, err in results if err]
print("RESULT " + json.dumps({"passed": sum(1 for _, e in results if e is None),
                              "total": len(results), "failures": failures}))
sys.stdout.flush()
os._exit(0)
