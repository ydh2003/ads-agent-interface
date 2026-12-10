"""Validate the minimal AEL-authored job result contract."""

from __future__ import print_function

import re
import time


NONCE_PATTERN = re.compile(r"^[A-Za-z0-9._-]+$")


class ResultError(RuntimeError):
    pass


class JobResult(object):
    __slots__ = ("raw", "nonce", "status", "fields")

    def __init__(self, raw, nonce, status, fields):
        self.raw = raw
        self.nonce = nonce
        self.status = status
        self.fields = fields

    @property
    def ok(self):
        return self.status == "OK"


def validate_nonce(nonce):
    if not NONCE_PATTERN.match(nonce):
        raise ResultError("nonce contains unsupported characters")
    return nonce


def parse_result(text, expected_nonce, expected_marker=None):
    validate_nonce(expected_nonce)
    fields = {}
    lines = text.splitlines()
    for line in lines:
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        fields.setdefault(key, []).append(value)

    if expected_nonce not in fields.get("NONCE", []):
        raise ResultError("result nonce does not match")
    if expected_nonce not in fields.get("END", []):
        raise ResultError("result END does not match")
    statuses = fields.get("STATUS", [])
    if len(statuses) != 1 or statuses[0] not in ("OK", "ERROR"):
        raise ResultError("result must contain one STATUS=OK|ERROR")
    if expected_marker and expected_marker not in text:
        raise ResultError("expected result marker is missing")
    return JobResult(text, expected_nonce, statuses[0], fields)


def wait_for_result(path, nonce, timeout_seconds, expected_marker=None):
    deadline = time.time() + timeout_seconds
    last_text = ""
    last_error = "result file is empty"
    while time.time() < deadline:
        try:
            with open(path, "r") as stream:
                last_text = stream.read()
        except IOError:
            last_text = ""
        if last_text:
            try:
                return parse_result(last_text, nonce, expected_marker)
            except ResultError as exc:
                last_error = str(exc)
        time.sleep(0.1)
    raise ResultError(
        "current nonce-matched terminal result did not appear: {0}; last={1!r}".format(
            last_error, last_text[:200]
        )
    )
