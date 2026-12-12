"""Export screenshot trios without labels. Give reviewers only the images directory."""

import argparse
import hashlib
import json
import secrets
from pathlib import Path

from .run import ARMS, HERE
from .summarize import summarize


def export(root: Path, dest: Path) -> None:
    results = summarize(root, include_screenshot_hashes=True)
    html = {case["id"] for case in json.loads((HERE / "cases.json").read_text()) if case["format"] == "html"}
    selected = sorted({r["case"] for r in results} & html)
    if not selected:
        raise ValueError("no browser tasks in this run")
    if any(r["status"] != "ok" for r in results if r["case"] in selected):
        raise ValueError("cannot blind incomplete screenshot trios")
    # Validate the entire set before creating a review. Copy exactly the bytes checked.
    verified = {}
    for row in results:
        if row["case"] not in selected:
            continue
        for width, expected in row["screenshot_sha256"].items():
            image = f"{row['case']}-{row['arm']}-{width}.png"
            if not expected:
                raise ValueError(f"missing screenshot digest: {image}; rerun browser.cjs")
            try:
                png = (root / "browser" / image).read_bytes()
            except OSError as exc:
                raise ValueError(f"unreadable screenshot: {image}") from exc
            if hashlib.sha256(png).hexdigest() != expected:
                raise ValueError(f"changed screenshot: {image}")
            verified[image] = png

    dest.mkdir(exist_ok=False)
    images = dest / "images"
    images.mkdir()
    key = {}
    for name in selected:
        arms = list(ARMS)
        secrets.SystemRandom().shuffle(arms)
        key[name] = dict(zip("ABC", arms))
        for label, arm in key[name].items():
            for width in (390, 1280):
                png = verified[f"{name}-{arm}-{width}.png"]
                (images / f"{name}-{label}-{width}.png").write_bytes(png)
    (dest / "answer-key.json").write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("dest", type=Path)
    args = parser.parse_args()
    export(args.root, args.dest)
