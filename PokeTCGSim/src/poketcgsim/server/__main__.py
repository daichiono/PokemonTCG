"""Explicit local entry point. Never create GCP resources or change auth policy."""
import os
import re
from pathlib import Path

from .app import create_app
from .auth import AccessConfig,AccessVerifier
from .store import SQLiteStore


def configured_app():
    config=AccessConfig(os.environ['PLAY_ACCESS_ISSUER'],os.environ['PLAY_ACCESS_AUDIENCE'],
                        tuple(e.strip().lower() for e in os.environ['PLAY_ACCESS_ALLOWED_EMAILS'].split(',')),
                        os.environ['PLAY_APP_ORIGIN'])
    backend=os.environ.get('PLAY_BACKEND','sqlite-local')
    if backend=='sqlite-local':
        if os.environ.get('K_SERVICE'):raise RuntimeError('Cloud Run cannot use ephemeral SQLite as durable storage')
        store=SQLiteStore(Path(os.environ['PLAY_LOCAL_DB']))
    elif backend=='firestore-gcs':
        from google.cloud import firestore,storage
        from .cloud_store import CloudStore
        from .budget import FirestoreBudget
        project=os.environ['PLAY_GCP_PROJECT'];database=os.environ['PLAY_FIRESTORE_DATABASE']
        bucket=os.environ['PLAY_GCS_BUCKET'];namespace=os.environ['PLAY_NAMESPACE']
        if not re.fullmatch(r'[a-z0-9-]{1,50}',namespace):raise ValueError('Invalid play namespace')
        # ADC and existing resources only; no API enabling, IAM or resource creation.
        db=firestore.Client(project=project,database=database)
        store=CloudStore(db,storage.Client(project=project).bucket(bucket),namespace,budget=FirestoreBudget(db))
    else:raise ValueError('Unknown PLAY_BACKEND')
    return create_app(store,AccessVerifier(config))


def main():
    import uvicorn
    # Local default is loopback. A future Cloud Run deployment uses PORT explicitly.
    cloud=bool(os.environ.get('K_SERVICE'))
    uvicorn.run(configured_app(),host='0.0.0.0' if cloud else '127.0.0.1',
                port=int(os.environ.get('PORT','8765')),workers=1,access_log=False,proxy_headers=False)


if __name__=='__main__':main()
