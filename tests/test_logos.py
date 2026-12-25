import io

import httpx
from PIL import Image

from atelier import logos


def picture():
    out = io.BytesIO()
    Image.new("RGBA", (40, 20), (0, 0, 0, 0)).save(out, "PNG")
    return out.getvalue()


def test_logos_are_fetched_once_without_token(tmp_path, monkeypatch):
    monkeypatch.setattr(logos, "data_dir", lambda: tmp_path)
    monkeypatch.setenv("HF_TOKEN", "hf_" + "a" * 30)
    asked = []

    def answer(req):
        asked.append(req)
        if req.url.host != "huggingface.co":
            return httpx.Response(200, content=b"<svg/>" if "nvidia" in req.url.path else picture())
        org = req.url.path.split("/")[3]
        if org == "openai":
            return httpx.Response(404)
        host = "evil.example" if org == "google" else "cdn-avatars.huggingface.co"
        return httpx.Response(200, json={"avatarUrl": f"https://{host}/{org}.png"})

    assert logos.cached() == {}
    c = httpx.Client(transport=httpx.MockTransport(answer))
    got = logos.fetch(c)
    assert set(got) == set(logos.ORGS) - {"openai", "google", "nvidia"}
    assert all(v.startswith("data:image/png;base64,") for v in got.values())
    assert not any("authorization" in r.headers or r.url.host == "evil.example" for r in asked)
    with Image.open(tmp_path / "logos" / "Qwen.png") as im:
        assert im.size == (128, 128) and im.getpixel((64, 64)) == (255, 255, 255)  # nothing became white
    asked.clear()
    logos.fetch(c)
    assert not any("Qwen" in r.url.path for r in asked)
    assert logos.cached() == got


def test_only_hugging_face_hosts():
    assert logos._host_ok("https://cdn-avatars.huggingface.co/x.png")
    for bad in ("http://cdn-avatars.huggingface.co/x", "https://huggingface.co.evil.example/x", "https://nothuggingface.co/x", "", "file:///etc/passwd"):
        assert not logos._host_ok(bad)
