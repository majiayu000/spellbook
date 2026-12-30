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


def test_cli_reads_counts_only_from_the_ranked_repository(monkeypatch, capsys):
    import json
    import sys

    html = """
    <article class="Box-row">
      <h2><a href="/stargazers-lab/forks">stargazers-lab / forks</a></h2>
      <a href="/other/project/stargazers">999</a>
      <a href="/other/project/forks">888</a>
      <a href="/stargazers-lab/forks/stargazers">1,234</a>
      <a href="/stargazers-lab/forks/forks?period=2y">56</a>
      <span class="d-inline-block float-sm-right">7 stars today</span>
    </article>
    <article class="Box-row">
      <h2><a href="/demo/tool">demo / tool</a></h2>
      <a href="/other/project/stargazers">123</a>
      <a href="/other/project/forks">456</a>
    </article>
    """
    monkeypatch.setattr(trending, "fetch_html", lambda url: html)
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "--limit", "2"])
    trending.main()

    first, second = json.loads(capsys.readouterr().out)["items"]
    assert (first["stars"], first["forks"], first["period_stars"]) == (1234, 56, 7)
    assert (second["stars"], second["forks"]) == (0, 0)


@pytest.mark.parametrize(("value", "expected"), [
    ("Chinese", "zh"), ("English", "en"), ("Japanese", "ja"),
    (" CHINESE ", "zh"), ("fr", "fr"), ("ZH", "zh"), (None, None),
])
def test_cli_requests_selected_spoken_language(monkeypatch, capsys, value, expected):
    import json
    import sys
    from urllib.parse import parse_qs, urlsplit

    observed = []

    def capture(url, **kwargs):
        observed.append(url)
        return []

    argv = [str(SCRIPT), "--since", "weekly", "--language", "Rust"]
    if value is not None:
        argv.extend(["--spoken-language", value])
    monkeypatch.setattr(trending, "scrape_trending", capture)
    monkeypatch.setattr(sys, "argv", argv)
    trending.main()
    meta = json.loads(capsys.readouterr().out)["meta"]
    assert observed == [meta["url"]]
    url = urlsplit(observed[0])
    assert url.path == "/trending/rust"
    expected_query = {"since": ["weekly"]}
    if expected is not None:
        expected_query["spoken_language_code"] = [expected]
    assert parse_qs(url.query) == expected_query


def test_cli_rejects_unknown_language_name_before_fetch(monkeypatch, capsys):
    import json
    import sys

    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "--spoken-language", "French"])
    monkeypatch.setattr(trending, "scrape_trending", lambda *a, **k: pytest.fail("unexpected fetch"))
    with pytest.raises(SystemExit) as exc:
        trending.main()
    assert exc.value.code == 1
    assert "two-letter" in json.loads(capsys.readouterr().out)["error"]
