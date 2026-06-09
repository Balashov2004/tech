import csv
import re
from pathlib import Path
from typing import Any

from supplier_bot.config import EXPORTS_DIR
from supplier_bot.models import SearchRequest


def safe_slug(text: str) -> str:
    slug = re.sub(r"[^a-zA-Zа-яА-Я0-9]+", "_", text.strip().lower()).strip("_")
    return slug or "suppliers"


def export_results_csv(results: list[dict[str, Any]], request: SearchRequest, out_dir: Path = EXPORTS_DIR) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    filename = f"suppliers_{safe_slug(request.category)}_{safe_slug(request.region or 'all')}.csv"
    path = out_dir / filename

    columns = [
        "score",
        "name",
        "categories",
        "city",
        "work_region",
        "min_order",
        "price",
        "certificates",
        "delivery",
        "contacts",
        "website",
        "source",
        "reasons",
        "notes",
    ]

    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns, delimiter=";")
        writer.writeheader()
        for supplier in results:
            writer.writerow({
                "score": supplier.get("display_score", supplier.get("score", 0)),
                "name": supplier["name"],
                "categories": ", ".join(supplier["categories"]),
                "city": supplier["city"],
                "work_region": supplier["work_region"],
                "min_order": supplier["min_order"],
                "price": supplier["price"],
                "certificates": ", ".join(supplier.get("certificates", [])),
                "delivery": supplier["delivery"],
                "contacts": supplier["contacts"],
                "website": supplier["website"],
                "source": supplier["source"],
                "reasons": ", ".join(supplier.get("reasons", [])),
                "notes": supplier["notes"],
            })

    return path
