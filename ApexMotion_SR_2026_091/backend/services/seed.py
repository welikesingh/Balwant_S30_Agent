import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def load_incident():
    with (ROOT / "data/incident.json").open(encoding="utf-8") as f:
        return json.load(f)
