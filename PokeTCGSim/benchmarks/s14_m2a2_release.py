"""Byte-preserving, allowlisted local container context. No build or deployment."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
import tarfile

ROOT=Path(__file__).resolve().parents[2]
INFRA=ROOT/'PokeTCGSim/infra/cloud-run'


def release_files(root=ROOT):
    paths=[p for p in (root/'PokeTCGSim/src').rglob('*') if p.is_file() and p.suffix in ('.py','.json') and '__pycache__' not in p.parts]
    for folder in ('Shared/schemas','Shared/catalogs','Shared/rules'):
        paths.extend(p for p in (root/folder).rglob('*.json') if p.is_file())
    # Only the immutable candidate and its retained base, never the whole data tree.
    paths.extend(root/'PokeTCGSim/data/ai_versions'/name for name in ('s11i-2a1e18957f71dfaf.json','s9-8ba8620b63aa239f.json'))
    paths.extend(root/'PokeTCGSim/infra/cloud-run'/name for name in ('Dockerfile','Dockerfile.dockerignore','requirements-linux-amd64.lock','preflight.py','compatibility_probe.py'))
    assert all(p.is_file() and not p.is_symlink() for p in paths)
    return sorted(paths,key=lambda p:p.relative_to(root).as_posix())


def prepare(target,root=ROOT):
    target=Path(target);assert not target.exists(),'Never overwrite an existing context'
    paths=release_files(root)
    manifest={'schema':'s14-play-release-1','files':{p.relative_to(root).as_posix():sha256(p.read_bytes()).hexdigest() for p in paths}}
    with tarfile.open(target,mode='x') as archive:
        for path in paths:
            content=path.read_bytes();info=tarfile.TarInfo(path.relative_to(root).as_posix());info.size=len(content);info.mode=0o444;info.mtime=0
            archive.addfile(info,BytesIO(content))
        content=(json.dumps(manifest,sort_keys=True,ensure_ascii=False,indent=2)+'\n').encode()
        info=tarfile.TarInfo('release-manifest.json');info.size=len(content);info.mode=0o444;archive.addfile(info,BytesIO(content))
    return {'file_count':len(paths),'source_bytes':sum(p.stat().st_size for p in paths),'archive_sha256':sha256(target.read_bytes()).hexdigest()}


if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('Explicit NEW local .tar path required; no cloud operations')
    print(json.dumps(prepare(sys.argv[1])))
