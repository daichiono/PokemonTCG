"""Benchmark-only atomic checkpoints; never changes AI/Batch identity.

Windows readers/virus scanners can temporarily deny rename/delete sharing.
Retry the same durable temporary file, never truncate the last valid checkpoint.
"""
import json
import os
import time
from pathlib import Path
from tempfile import NamedTemporaryFile


def write_json(path, value, *, retry_seconds=2.0):
    path = Path(path)
    temporary = None
    try:
        with NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                suffix='.tmp', delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        deadline = time.monotonic() + retry_seconds
        while True:
            try:
                os.replace(temporary, path)
                break
            except PermissionError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(.025)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
