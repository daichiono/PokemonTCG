UPDATE decks SET short_name='イルカマン', name=CASE WHEN name='水：メガスターミー＋イルカマン' THEN 'イルカマン：メガスターミー＋イルカマン' ELSE name END WHERE id='water';
UPDATE decks SET short_name='スターミー', name=CASE WHEN name='旧水：メガスターミー＋メガユキメノコ' THEN 'スターミー：メガスターミー＋メガユキメノコ' ELSE name END, guide=REPLACE(guide,'旧水の複数版','スターミーの複数版') WHERE id='old-water';
UPDATE guides SET body=REPLACE(body,'旧水の複数版','スターミーの複数版') WHERE version_id='old-water-v1.2';
