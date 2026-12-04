from atelier import pixel
from atelier.tasks.builders import SPRITE_ONE_EYE

GOOD = [
    "................",
    "......KKKK......",
    "....KKLLLLKK....",
    "...KLLLLLLLLK...",
    "..KLLLLLLLLLLK..",
    "..KLLKKLLKKLLK..",
    ".KLLLKWLLKWLLLK.",
    ".KLLLKKLLKKLLLK.",
    ".KBLLLLLLLLLLBK.",
    ".KBBLLLKKLLLBBK.",
    ".KBBBLLLLLLBBBK.",
    ".KDBBBBBBBBBBDK.",
    "..KDDDDDDDDDDK..",
    "...KKKKKKKKKK...",
    "................",
    "................",
]


def test_good_sprite_scores_high():
    g = pixel.grade_grid(GOOD, 16, 16, pixel.WATER_PALETTE)
    assert g.score >= 90, g.summary()


def test_vision_sprite_is_16x16_and_asymmetric():
    assert len(SPRITE_ONE_EYE) == 16 and all(len(r) == 16 for r in SPRITE_ONE_EYE)
    g = pixel.grade_grid(SPRITE_ONE_EYE, 16, 16, pixel.WATER_PALETTE)
    assert g.parts["Symmetrie"] < 20


def test_wrong_size_and_stray_pixels():
    bad = [r[:15] for r in GOOD[:15]]
    bad[0] = "K" + bad[0][1:]
    g = pixel.grade_grid(bad, 16, 16, pixel.WATER_PALETTE)
    assert g.parts["Größe"] == 0
    assert g.parts["Sauberkeit"] < 15


def test_empty_and_missing():
    assert pixel.grade_grid(None, 16, 16, pixel.WATER_PALETTE).score == 0
    assert pixel.grade_grid(["." * 16] * 16, 16, 16, pixel.WATER_PALETTE).score == 0


def test_extract_grid_from_answer():
    text = "Hier ist mein Monster:\n```\n" + "\n".join(GOOD) + "\n```\nViel Spaß!"
    assert pixel.extract_grid(text, 16, pixel.WATER_PALETTE) == GOOD
    plain = "Monster:\n" + "\n".join(" ".join(r) for r in GOOD)
    assert pixel.extract_grid(plain, 16, pixel.WATER_PALETTE) == GOOD[:14] or len(pixel.extract_grid(plain, 16, pixel.WATER_PALETTE)) >= 14


def test_render_png():
    png = pixel.render(GOOD, pixel.WATER_PALETTE, scale=2)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"


def test_empty_frame_and_block_do_not_pass():
    from atelier import pixel as px
    frame = ["K" * 16] + ["K" + "." * 14 + "K"] * 14 + ["K" * 16]
    block = ["K" * 8] * 8
    pal = px.WATER_PALETTE
    assert px.grade_grid(frame, 16, 16, pal).score < 50
    assert px.grade_grid(block, 16, 16, pal).score < 30
    assert px.grade_grid(GOOD, 16, 16, pal).score >= 90
