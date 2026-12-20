"""Resolve user-provided card images by verified printing ID only."""
from pathlib import Path
import re

from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS

DEFAULT_IMAGE_DIR = DEFAULT_SCHEMAS.parents[1] / "PokeTCGSim" / "assets" / "card-images"
PRINTING_ID = re.compile(r"official:(\d+)(?:-(left|right))?$")


class CardImages:
    def __init__(self, directory=DEFAULT_IMAGE_DIR):
        self.directory = Path(directory).resolve()

    def path(self, printing_id):
        match = PRINTING_ID.fullmatch(printing_id)
        if not match:
            return None
        stem = match[1] + (f"-{match[2]}" if match[2] else "")
        for extension in (".png", ".jpg", ".jpeg", ".webp"):
            candidate = self.directory / (stem+extension)
            if candidate.is_file() and candidate.resolve().parent == self.directory:
                return candidate
        return None

    def official_url(self, printing_id):
        match = PRINTING_ID.fullmatch(printing_id)
        return f"https://www.pokemon-card.com/card-search/details.php/card/{match[1]}/" if match else None
