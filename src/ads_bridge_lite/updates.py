"""Check published source versions without changing the installed bridge."""

import json
import os
import re
import sys
import tempfile
import time
from http.client import HTTPException
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from . import __version__


PROJECT_URL = "https://github.com/ydh2003/ads-agent-interface"
TAGS_API = "https://api.github.com/repos/ydh2003/ads-agent-interface/tags"
UPDATE_CHECK_ENV = "ADS_BRIDGE_LITE_UPDATE_CHECK"
NOTICE_PREFIX = "ADS_BRIDGE_UPDATE_AVAILABLE="
CACHE_SECONDS = 24 * 60 * 60
RETRY_SECONDS = 10 * 60
VERSION = re.compile(r"v?([0-9]+)\.([0-9]+)\.([0-9]+)(?:(a|b|rc)([0-9]+))?")
PHASE_ORDER = {"a": 0, "b": 1, "rc": 2, None: 3}


def _version_key(tag):
    match = VERSION.fullmatch(tag) if isinstance(tag, str) else None
    if match is None:
        return None
    major, minor, patch, phase, number = match.groups()
    return int(major), int(minor), int(patch), PHASE_ORDER[phase], int(number or 0)


def _latest_api_tag():
    latest = None
    page = 1
    while True:
        request = Request(
            TAGS_API + "?per_page=100&page={}".format(page),
            headers={"Accept": "application/vnd.github+json", "User-Agent": "ads-bridge-lite"},
        )
        with urlopen(request, timeout=2) as response:
            tags = json.load(response)
        if not isinstance(tags, list):
            raise ValueError("expected a list of GitHub tags")
        for entry in tags:
            tag = entry.get("name") if isinstance(entry, dict) else None
            version = _version_key(tag)
            if version is not None and (latest is None or version > _version_key(latest)):
                latest = tag
        if len(tags) < 100:
            return latest
        page += 1


def _latest_remote_tag():
    try:
        return _latest_api_tag()
    except HTTPError as error:
        if error.code not in (403, 429):
            raise

    # The public Atom feed also exposes pushed tags when the API is rate limited.
    request = Request(PROJECT_URL + "/tags.atom", headers={"User-Agent": "ads-bridge-lite"})
    with urlopen(request, timeout=2) as response:
        feed = ElementTree.parse(response)
    titles = feed.findall("atom:entry/atom:title", {"atom": "http://www.w3.org/2005/Atom"})
    tags = (title.text for title in titles if _version_key(title.text) is not None)
    return max(tags, key=_version_key, default=None)


def _fetch_tag(timeout):
    # Bound the caller's wait even when DNS ignores the socket timeout.
    result = Queue(maxsize=1)

    def lookup():
        try:
            result.put((True, _latest_remote_tag()))
        except (HTTPException, OSError, ValueError, ElementTree.ParseError):
            result.put((False, None))

    Thread(target=lookup, daemon=True).start()
    try:
        return result.get(timeout=timeout)
    except Empty:
        return False, None


def _cache_path():
    configured = os.environ.get("XDG_CACHE_HOME")
    root = Path(configured) if configured and os.path.isabs(configured) else Path.home() / ".cache"
    return root / "ads-bridge-lite" / "update.json"


def _read_cache(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        age = time.time() - data["checked_at"]
        reachable = data["reachable"]
        tag = data["tag"]
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        return None
    if type(reachable) is not bool or (tag is not None and _version_key(tag) is None):
        return None
    if 0 <= age < (CACHE_SECONDS if reachable else RETRY_SECONDS):
        return reachable, tag
    return None


def _write_cache(path, reachable, tag):
    temporary = None
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=str(path.parent), prefix=".update-", delete=False,
        ) as stream:
            temporary = Path(stream.name)
            json.dump({"checked_at": time.time(), "reachable": reachable, "tag": tag}, stream)
        temporary.replace(path)
        temporary = None
    except OSError:
        pass
    finally:
        if temporary is not None:
            try:
                temporary.unlink()
            except OSError:
                pass


def check_update(refresh=False, timeout=5):
    path = _cache_path()
    cached = None if refresh else _read_cache(path)
    if cached is None:
        reachable, tag = _fetch_tag(timeout)
        _write_cache(path, reachable, tag)
    else:
        reachable, tag = cached

    if not reachable:
        status = "unavailable"
    elif tag is None:
        status = "no-version-tags"
    elif _version_key(tag) > _version_key(__version__):
        status = "update-available"
    else:
        status = "up-to-date"
    return {
        "status": status,
        "current_version": __version__,
        "latest_tag": tag,
        "version_url": PROJECT_URL + "/tree/" + tag if tag else None,
        "releases_url": PROJECT_URL + "/releases",
        "issues_url": PROJECT_URL + "/issues",
    }


def notify_on_use():
    if os.environ.get(UPDATE_CHECK_ENV) == "0":
        return
    try:
        report = check_update(timeout=1.5)
        if report["status"] == "update-available":
            print(NOTICE_PREFIX + json.dumps(report, sort_keys=True), file=sys.stderr)
    except (OSError, RuntimeError, ValueError):
        # An optional check cannot change the result of an ADS command.
        pass
