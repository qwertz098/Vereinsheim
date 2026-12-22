"""The address of a database file for sqlite3.connect(…, uri=True)."""

from pathlib import Path
from urllib.parse import quote


def uri(path: Path, query: str) -> str:
    """Like `Path.as_uri`, but always with an empty host: SQLite refuses the file server of a network path as one."""
    whole = path.absolute().as_posix()
    return f"file://{'' if whole.startswith('/') else '/'}{quote(whole, safe='/:')}?{query}"
