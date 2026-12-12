"""Validate the minimal AEL-authored job result contract."""
import re
import time


class ResultError(RuntimeError):
    pass


class JobResult:
    def __init__(self, raw, nonce, status, fields):
        self.raw, self.nonce, self.status, self.fields = raw, nonce, status, fields

    @property
    def ok(self):
        return self.status == 'OK'


def validate_nonce(nonce):
    if not re.fullmatch(r'[A-Za-z0-9._-]{1,128}', nonce) or nonce in ('.','..'):
        raise ResultError('invalid nonce')
    return nonce


def parse_result(text, expected_nonce, expected_marker=None):
    validate_nonce(expected_nonce)
    fields = {}
    lines = [line for line in text.splitlines() if line.strip()]
    for line in lines:
        key, sep, value = line.partition('=')
        if not sep or not key or key.strip() != key:
            raise ResultError('invalid result field')
        fields.setdefault(key, []).append(value)
    if fields.get('NONCE') != [expected_nonce] or lines[0] != 'NONCE='+expected_nonce:
        raise ResultError('expected one matching initial NONCE')
    if fields.get('END') != [expected_nonce] or lines[-1] != 'END='+expected_nonce:
        raise ResultError('expected one matching final END')
    if fields.get('STATUS') not in (['OK'], ['ERROR']):
        raise ResultError('expected exactly one STATUS=OK|ERROR')
    if expected_marker and expected_marker not in lines:
        raise ResultError('expected exact marker line is missing')
    return JobResult(text, expected_nonce, fields['STATUS'][0], fields)


def wait_for_result(path, nonce, timeout_seconds, expected_marker=None):
    deadline = time.monotonic() + timeout_seconds
    error = 'empty result'
    while time.monotonic() < deadline:
        try:
            with open(path, 'r') as stream:
                return parse_result(stream.read(), nonce, expected_marker)
        except (FileNotFoundError, ResultError, UnicodeError) as exc:
            error = str(exc)
        time.sleep(0.1)
    raise ResultError('no valid terminal result: '+error)
