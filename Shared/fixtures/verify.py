"""Shared contract validation only. No simulator code."""
import hashlib
import json
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[2]
def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))

seed_schema = read("Shared/schemas/dashboard-seed.schema.json")
exchange_schema = read("Shared/schemas/exchange.schema.json")
registry = Registry().with_resource(seed_schema["$id"], Resource.from_contents(seed_schema))
fixture = read("Shared/fixtures/exchange-v1.json")
validator = Draft202012Validator(exchange_schema, registry=registry, format_checker=FormatChecker())
validator.validate(fixture)
payload = fixture["payload"]
assert payload == read("Shared/seed/dashboard.json")
canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
assert canonical == (ROOT / "Shared/fixtures/canonical-payload.txt").read_text(encoding="utf-8")
assert "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest() == fixture["content_hash"]
assert json.loads(json.dumps(fixture, ensure_ascii=False)) == fixture
invalid = dict(fixture, schema_version="2.0.0")
assert not validator.is_valid(invalid)
print("PASS Python 3.12: schema, round-trip, canonical bytes/hash, unknown major rejection")
