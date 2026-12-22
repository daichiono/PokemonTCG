-- Display labels only. Preserve IDs, versions, recipes and match history.
UPDATE decks
SET short_name = 'イルカマン',
    name = 'イルカマン：メガスターミー＋イルカマン'
WHERE id = 'water'
  AND short_name = 'ヒトデマン'
  AND name = 'ヒトデマン：メガスターミー＋イルカマン';
