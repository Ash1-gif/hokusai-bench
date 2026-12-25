"""Sprungspiel: plays the keys from tasten.txt and draws every tenth picture into film.txt."""
from physik import jump, land, move

PLATFORMS = [{"left": 0, "right": 300, "top": 0, "thick": 10}, {"left": 300, "right": 620, "top": 120, "thick": 10}]
WIDE, HIGH = 31, 12


def picture(figure):
    """The scene in letters: o is the figure, # a platform."""
    rows = [[" "] * WIDE for _ in range(HIGH)]
    for p in PLATFORMS:
        for c in range(p["left"] // 20, min(p["right"] // 20, WIDE)):
            rows[HIGH - 1 - p["top"] // 40][c] = "#"
    row, col = HIGH - 2 - int(figure["y"] // 40), int(figure["x"] // 20)
    if 0 <= row < HIGH and 0 <= col < WIDE:
        rows[row][col] = "o"
    return "\n".join("".join(r).rstrip() for r in rows)


def play(keys):
    """One letter per tenth of a second: s jumps, r walks right, . waits."""
    figure = {"x": 100.0, "y": 400.0, "old_y": 400.0, "speed": 0.0, "stands": False}
    film = []
    for key in keys:
        if key == "s":
            jump(figure)
        for _ in range(6):
            if key == "r":
                figure["x"] += 5
            move(figure)
            land(figure, PLATFORMS)
        film.append(picture(figure))
    return figure, film


def main():
    with open("tasten.txt", encoding="utf-8") as f:
        keys = f.read().strip()
    figure, film = play(keys)
    with open("film.txt", "w", encoding="utf-8") as f:
        f.write("\n--------\n".join(film) + "\n")
    print("Figur steht" if figure["stands"] else "Figur fällt", "bei Höhe", round(figure["y"]))


if __name__ == "__main__":
    main()
