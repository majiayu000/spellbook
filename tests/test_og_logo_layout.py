"""Exercise the social-card CLI and inspect the exported PNGs."""

from itertools import groupby
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageChops
import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "skills/web-asset-generator/scripts/generate_og_images.py"
CARDS = ("og-image.png", "twitter-image.png", "og-square.png")


@pytest.mark.parametrize("option", ["--logo", "--image"])
def test_multiline_slogan_renders_below_logo(tmp_path, option):
    logo = tmp_path / "logo.png"
    Image.new("RGB", (400, 400), "magenta").save(logo)
    # Four explicit lines fit on every card. Solid, distinct colors let us
    # check the actual rendered pixels without assuming a particular font.
    slogan = "\n".join(["MMMMMMMMMMMM"] * 4)
    output = tmp_path / option[2:]
    subprocess.run(
        [sys.executable, str(SCRIPT), str(output), option, str(logo),
         "--text", slogan, "--bg-color", "white", "--text-color", "black", "--validate"],
        check=True, capture_output=True, text=True, timeout=30,
    )
    for filename in CARDS:
        with Image.open(output / filename) as image:
            # Only text darkens red; only the magenta logo has red > green.
            ink = image.getchannel("R").point(lambda value: 255 if value < 128 else 0)
            ink_box = ink.getbbox()
            assert ink_box is not None, (option, filename, "text missing")
            logo_mask = ImageChops.subtract(image.getchannel("R"), image.getchannel("G"))
            logo_box = logo_mask.getbbox()
            assert logo_box is not None, (option, filename, "logo missing")
            assert ink_box[1] > logo_box[3], (option, filename, ink_box, logo_box)
            assert ink_box[3] < image.height, (option, filename, "text clipped")
            rows = ink.getprojection()[1]
            assert sum(1 for occupied, _ in groupby(rows) if occupied) == 4


def test_text_only_slogan_stays_centered(tmp_path):
    subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path), "--text", "Tagline",
         "--bg-color", "white", "--text-color", "black", "--validate"],
        check=True, capture_output=True, text=True, timeout=30,
    )
    for filename in CARDS:
        with Image.open(tmp_path / filename) as image:
            ink = image.getchannel("R").point(lambda value: 255 if value < 128 else 0)
            box = ink.getbbox()
            assert box is not None, filename
            # Pixel bearings and threshold rounding can shift either edge slightly.
            assert abs(box[1] - (image.height - box[3])) <= 4, (filename, box)


@pytest.mark.parametrize("option,target,alias", [
    ("--image", "og-image.png", "direct"),
    ("--logo", "og-square.png", "hardlink"),
    ("--image", "meta-tags.txt", "direct"),
])
def test_input_alias_is_rejected_before_writing_cards(tmp_path, option, target, alias):
    output = tmp_path / "cards"
    output.mkdir()
    destination = output / target
    source = destination if alias == "direct" else tmp_path / "original.png"
    Image.new("RGB", (37, 19), "magenta").save(source, format="PNG")
    if alias == "hardlink":
        destination.hardlink_to(source)
    before = source.read_bytes()
    args = [sys.executable, str(SCRIPT), str(output), option, str(source)]
    if option == "--logo":
        args += ["--text", "Release"]
    result = subprocess.run(args, capture_output=True, text=True, timeout=30)
    assert result.returncode == 1
    assert "would overwrite input" in result.stderr
    assert result.stdout == ""
    assert source.read_bytes() == destination.read_bytes() == before
    assert {p.name for p in output.iterdir()} == {target}


def test_late_layout_error_preserves_existing_bundle(tmp_path, monkeypatch, capsys):
    import runpy

    main = runpy.run_path(str(SCRIPT))["main"]
    names = (*CARDS, "meta-tags.txt")
    before = {name: f"previous {name}".encode() for name in names}
    for name, data in before.items():
        (tmp_path / name).write_bytes(data)

    def render(size, **kwargs):
        if size == (1200, 1200):
            raise ValueError("text is too long to fit social images without truncation")
        return Image.new("RGB", (1, 1))

    monkeypatch.setitem(main.__globals__, "make_image", render)
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), str(tmp_path), "--text", "New"])
    assert main() == 1
    captured = capsys.readouterr()
    assert "text is too long" in captured.err
    assert captured.out == ""
    assert {name: (tmp_path / name).read_bytes() for name in names} == before
