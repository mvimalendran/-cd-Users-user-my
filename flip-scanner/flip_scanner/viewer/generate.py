"""Writes the hits log out to data/hits.json for the static viewer to fetch."""

import json
from typing import Any, Dict, List

from ..config import VIEWER_HITS_JSON_PATH


def write_hits_json(hits: List[Dict[str, Any]]) -> None:
    VIEWER_HITS_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(VIEWER_HITS_JSON_PATH, "w") as f:
        json.dump(hits, f, indent=2, default=str)
