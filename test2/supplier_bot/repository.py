import json
from typing import Any

from supplier_bot.config import DATA_PATH


def load_suppliers() -> list[dict[str, Any]]:
    with DATA_PATH.open("r", encoding="utf-8-sig") as file:
        return json.load(file)
