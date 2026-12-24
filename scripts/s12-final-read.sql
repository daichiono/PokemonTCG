SELECT id,deck_id,version,status,parent_version_id,ruleset_id,content_hash FROM deck_versions ORDER BY id;
SELECT r.version_id,r.card_id,c.name,r.quantity,r.position FROM recipe_items r JOIN cards c ON c.id=r.card_id ORDER BY r.version_id,r.position;
SELECT version_a_id,version_b_id,deck_a_id,deck_b_id,first_side,winner_side,COUNT(*) AS games FROM matches WHERE id NOT IN (SELECT match_id FROM cancelled_matches) GROUP BY version_a_id,version_b_id,deck_a_id,deck_b_id,first_side,winner_side ORDER BY deck_a_id,deck_b_id;
SELECT deck_a_id,deck_b_id,wins_a,wins_b FROM historical_pair_totals ORDER BY id;
