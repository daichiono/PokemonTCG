"""Atomic display/export files; SQLite remains the authoritative checkpoint."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
import time


def write_json(path, value, retry_seconds=2.):
    path=Path(path);temporary=None
    try:
        with NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,suffix='.tmp',delete=False) as stream:
            temporary=Path(stream.name)
            json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)
            stream.flush();os.fsync(stream.fileno())
        deadline=time.monotonic()+retry_seconds
        while True:
            try:
                os.replace(temporary,path);break
            except PermissionError:
                if time.monotonic()>=deadline:raise
                time.sleep(.025)
    finally:
        if temporary is not None and temporary.exists():temporary.unlink()
