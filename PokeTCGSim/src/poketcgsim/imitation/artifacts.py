"""Explicit local audit/plan artifacts only; no trained model persistence."""
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from poketcgsim.teaching.records import encoded


def export(path,document):
    path=Path(path)
    if not path.name.endswith('.ptcgimit.json'):raise ValueError('専用拡張子 .ptcgimit.json を指定してください')
    temporary=None
    try:
        with NamedTemporaryFile('w',encoding='utf-8',dir=path.parent,delete=False) as stream:
            temporary=Path(stream.name);stream.write(encoded(document)+'\n');stream.flush();os.fsync(stream.fileno())
        if os.name=='nt':os.rename(temporary,path)
        else:os.link(temporary,path)
    finally:
        if temporary:temporary.unlink(missing_ok=True)
