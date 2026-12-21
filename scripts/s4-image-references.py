"""Resolve official image links from the already verified card reference pages."""
import json
import re
from pathlib import Path

root = Path(__file__).resolve().parents[1]
cache = root / '.wrangler/official-card-cache'
references = root / 'Shared/rules/official-decks'
ids = {card['official_id'] for path in references.glob('*.json')
       for card in json.loads(path.read_text(encoding='utf-8-sig'))['cards']}
links = {}
for number in sorted(ids):
    page = (cache / f'{number}.html').read_text(encoding='utf-8-sig')
    match = re.search(r'<img class="fit" src="(/assets/images/card_images/large/[^"<>]+)"', page)
    if not match:
        raise ValueError(f'Official image URL not verified: {number}')
    links[number] = 'https://www.pokemon-card.com' + match[1]
output = root / 'Shared/rules/official-image-links.json'
output.write_text(json.dumps(links, indent=2) + '\n', encoding='utf-8')
print(f'{len(links)} official card image links verified')
