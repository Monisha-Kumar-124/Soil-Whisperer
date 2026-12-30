"""Entry point for running Soil Whisperer locally."""

from __future__ import annotations

import os
import sys

try:
    import sqlite3  # noqa: F401
except ImportError:
    import pysqlite3  # type: ignore

    sys.modules["sqlite3"] = pysqlite3
    sys.modules["sqlite3.dbapi2"] = pysqlite3.dbapi2

from dotenv import load_dotenv

load_dotenv()

from app import create_app  # noqa: E402

app = create_app(os.environ.get("FLASK_ENV", "development"))

if __name__ == "__main__":
    debug_flag = app.config.get("DEBUG", False)
    host = os.environ.get("FLASK_HOST", "127.0.0.1")
    port = int(os.environ.get("FLASK_PORT", "5000"))
    app.run(host=host, port=port, debug=debug_flag)
