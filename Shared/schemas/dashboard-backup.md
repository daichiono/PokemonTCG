# S13-C namespace note

The existing 1.2 human-data backup and 1.1 inventory exchange remain unchanged. New `simulation_*` tables are deliberately excluded from those contracts. Export each Simulation snapshot through `/api/simulations/<id>/export` for a separate `s13-dashboard-report-1` backup, or back up the complete local Wrangler persistence directory. See [Simulation handoff](simulation-report.md). “Every durable application table” below refers to the original human-data namespace.

# D3 Local backup format

The /api/backup endpoint emits schema_version 1.2.0, source dashboard-backup, export_id, UTC created_at, payload and SHA-256 content_hash. Payload contains every durable application table (cards, decks, all deck_versions, current_versions, recipe_items, historical_pair_totals, matches including cancelled records, match_factors, inventory, guides, purchase_items, audit_log, cancelled_matches, match_requests and imported_exports). Hash normalization follows Shared v1.0 rules. This is an archival export; the existing 1.1 exchange endpoint remains the current-deck snapshot and supports inventory-only restore against identical data. Complete database restore uses the offline Wrangler persistence directory backup described in README. Never import a raw archive as a 1.1 exchange envelope.
