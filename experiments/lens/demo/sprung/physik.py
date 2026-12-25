"""Movement of the figure. y counts upwards, 60 steps make one second."""

STEP = 1 / 60
GRAVITY = -2400.0


def move(figure):
    """One step: gravity makes the figure faster, the speed changes the place."""
    figure["old_y"] = figure["y"]
    figure["speed"] += GRAVITY * STEP
    figure["y"] += figure["speed"] * STEP


def land(figure, platforms):
    """Stands on a platform when the feet pass its top from above."""
    figure["stands"] = False
    for p in platforms:
        over = p["left"] <= figure["x"] <= p["right"]
        if over and p["top"] - p["thick"] <= figure["y"] <= p["top"]:
            figure["y"], figure["speed"], figure["stands"] = p["top"], 0.0, True


def jump(figure):
    """Only from the ground."""
    if figure["stands"]:
        figure["speed"] = 900.0
        figure["stands"] = False
