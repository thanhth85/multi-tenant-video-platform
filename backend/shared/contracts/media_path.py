"""Shared media path contract: t/{tenant}/{slug}."""
from uuid import UUID
import re

PATH_RE = re.compile(r'^t/([0-9a-f-]{36})/([a-zA-Z0-9_-]{1,100})$')


def parse_path(path):
    match = PATH_RE.fullmatch(path or '')
    if not match:
        raise ValueError('Invalid tenant media path')
    return UUID(match.group(1)), match.group(2)
