"""Container startup/build check; never silently rewrite source fingerprints."""
from hashlib import sha256
import json
from pathlib import Path
import sys


def main(root=None):
    sys.dont_write_bytecode=True
    root=Path(root) if root else Path(__file__).resolve().parents[3]
    manifest=json.loads((root/'release-manifest.json').read_text(encoding='utf-8'))
    assert manifest['schema']=='s14-play-release-1'
    actual={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
    assert actual==set(manifest['files'])|{'release-manifest.json'},'Unexpected files in release context'
    for name,expected in manifest['files'].items():
        path=root/name
        assert path.is_file() and sha256(path.read_bytes()).hexdigest()==expected,name
    from poketcgsim.agents.versions import is_supported
    from poketcgsim.server.service import ALLOWED_AI,source_identity
    from poketcgsim.storage.recipe_catalog import load_catalog
    assert all(is_supported(v) for v in ALLOWED_AI)
    assert sum(load_catalog().support(v)['supported'] for v in load_catalog().versions)==7
    assert not any(k.startswith(('PySide6','shiboken6')) for k in sys.modules)
    return {'manifest_files':len(manifest['files']),'release_identity':source_identity(),'AI_configs_valid':True,'Qt_loaded':False}


if __name__=='__main__':print(json.dumps(main()))
