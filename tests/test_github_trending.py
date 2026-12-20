"""Check the same repository markup used by the trending scraper, without network I/O."""

import importlib.util
from pathlib import Path

import pytest
from bs4 import BeautifulSoup


SCRIPT = Path(__file__).resolve().parents[1] / "skills/github-trending/scripts/fetch_trending.py"
spec = importlib.util.spec_from_file_location("fetch_trending", SCRIPT)
trending = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trending)


def repository(label):
    article = BeautifulSoup(
        f"""
        <article class="Box-row">
          <h2><a href="/example/repo">example / repo</a></h2>
          <p>Version 2.0</p>
          <a href="/example/repo/stargazers">17,458</a>
          <a href="/example/repo/forks">1.2k</a>
          <small>Built by 3 people</small>
          {label}
        </article>
        """,
        "html.parser",
    ).article
    return trending.parse_repository(article)


@pytest.mark.parametrize(("label", "expected"), [
    ("6,347 stars this week", 6347),
    ("1 star this week", 1),
    ("1,078 stars today", 1078),
    ("0 stars today", 0),
    ("8,209 stars this month", 8209),
    ("1.5k stars this week", 1500),
    ("2K stars today", 2000),
    ("unknown stars this week", None),
    ("1,2 stars this week", None),
    ("", None),
])
def test_period_label(label, expected):
    item = repository(f'<span class="d-inline-block float-sm-right">{label}</span>')
    assert item["stars"] == 17458
    assert item["forks"] == 1200
    assert item["stars_today"] == (expected or 0)
    assert item["period_stars"] == expected


def test_period_label_without_layout_classes():
    assert repository("<small>349 stars this week</small>")["period_stars"] == 349


def test_missing_period_is_distinct_from_zero():
    item = repository("")
    assert item["period_stars"] is None
    assert item["stars_today"] == 0


def test_developer_login_comes_from_profile_link():
    article = BeautifulSoup(
        """
        <article>
          <h2><a href="/example-dev">Example Dev</a></h2>
          <div class="f6"><a href="/example-dev/widget">widget</a></div>
        </article>
        """,
        "html.parser",
    ).article
    item = trending.parse_developer(article)
    assert item["login"] == "example-dev"
    assert item["name"] == "Example Dev"
    assert item["url"] == "https://github.com/example-dev"
    assert item["popular_repository"] == "widget"
