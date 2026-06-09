from typing import Any

from supplier_bot.models import SearchRequest
from supplier_bot.repository import load_suppliers

NORMAL_FORMS = {
    "молочные": "молочная",
    "молочный": "молочная",
    "молочку": "молоко",
    "молочка": "молоко",
    "продукты": "продукция",
    "продукт": "продукция",
    "екатеринбурге": "екатеринбург",
    "екб": "екатеринбург",
    "москве": "москва",
    "мск": "москва",
    "питере": "петербург",
    "спб": "петербург",
    "сибири": "сибирь",
    "урале": "урал",
}

CATEGORY_SYNONYMS = {
    "молочная": {"молоко", "сыр", "йогурт", "сливки", "молочная", "продукция"},
    "молоко": {"молочная", "продукция", "сыр", "йогурт", "сливки"},
    "упаковка": {"контейнеры", "стаканы", "пакеты", "крафт", "takeaway"},
    "контейнеры": {"упаковка", "пакеты", "takeaway"},
    "ингредиенты": {"мука", "сахар", "смеси", "пищевые", "добавки", "пекарня"},
    "заморозка": {"овощи", "ягоды", "полуфабрикаты", "фрост"},
    "мясо": {"птица", "полуфабрикаты", "белок"},
    "рыба": {"морепродукты", "заморозка", "филе"},
    "снеки": {"батончики", "готовая", "продукция", "бакалея"},
}

GENERIC_WORDS = {"товары", "товар", "для", "нужны", "нужен", "найти", "поставщик", "поставщики"}


def normalize_tokens(text: str) -> list[str]:
    raw_tokens = text.lower().replace("ё", "е").replace("/", " ").split()
    tokens = []
    for token in raw_tokens:
        cleaned = "".join(char for char in token if char.isalnum() or char == "-")
        if not cleaned or cleaned in GENERIC_WORDS:
            continue
        tokens.append(NORMAL_FORMS.get(cleaned, cleaned))
    return tokens


def normalize(text: str) -> str:
    return " ".join(normalize_tokens(text))


def expand_tokens(tokens: set[str]) -> set[str]:
    expanded = set(tokens)
    for token in list(tokens):
        expanded.update(CATEGORY_SYNONYMS.get(token, set()))
    if {"молочная", "продукция"} <= expanded:
        expanded.update({"молоко", "сыр", "йогурт", "сливки"})
    return expanded


def token_match(query: str, values: list[str]) -> int:
    query_norm = normalize(query)
    if not query_norm:
        return 0

    score = 0
    query_words = expand_tokens(set(query_norm.split()))

    for value in values:
        value_norm = normalize(value)
        value_words = expand_tokens(set(value_norm.split()))

        if query_norm == value_norm:
            score += 45
        elif query_norm in value_norm or value_norm in query_norm:
            score += 30

        overlap = query_words & value_words
        score += len(overlap) * 12

    return score


def score_supplier(supplier: dict[str, Any], request: SearchRequest) -> tuple[int, list[str]]:
    score = 0
    reasons: list[str] = []

    category_score = token_match(request.category, supplier["categories"])
    if category_score:
        score += category_score
        reasons.append("совпадает с категорией товара")

    region_values = [supplier["city"], supplier["work_region"], *supplier["regions"]]
    region_score = token_match(request.region, region_values)
    city_score = token_match(request.region, [supplier["city"]])
    if request.region and city_score:
        score += region_score + 120
        reasons.append("находится в нужном городе")
    elif request.region and region_score:
        score += region_score
        reasons.append("работает в нужном городе или регионе")
    elif request.region:
        score -= 12
        reasons.append("регион не основной, стоит уточнить доставку")

    if supplier.get("certificates"):
        score += min(len(supplier["certificates"]) * 5, 18)
        reasons.append("есть документы или сертификаты")

    delivery = normalize(supplier.get("delivery", ""))
    if any(word in delivery for word in ["доставка", "рефрижератор", "тк", "транспорт"]):
        score += 10
        reasons.append("понятные условия доставки")

    min_order = normalize(supplier.get("min_order", ""))
    if any(word in min_order for word in ["30", "50", "1", "10"]):
        score += 8
        reasons.append("низкий или умеренный минимальный заказ")

    if supplier.get("price"):
        score += 7
        reasons.append("есть ориентировочные цены")

    return score, reasons


def search_suppliers(request: SearchRequest) -> list[dict[str, Any]]:
    results = []

    for supplier in load_suppliers():
        category_score = token_match(request.category, supplier["categories"])
        if category_score == 0:
            continue

        score, reasons = score_supplier(supplier, request)
        if score > 0:
            enriched = dict(supplier)
            enriched["score"] = score
            enriched["display_score"] = min(100, score)
            enriched["reasons"] = reasons
            enriched["city_match"] = bool(request.region and token_match(request.region, [supplier["city"]]))
            results.append(enriched)

    results.sort(key=lambda item: (item.get("city_match", False), item["score"]), reverse=True)
    return results[: request.limit]


def parse_request_text(text: str, command: str = "") -> SearchRequest | None:
    cleaned = text.strip()
    if command and cleaned.startswith(command):
        cleaned = cleaned[len(command):].strip()

    if not cleaned:
        return None

    if ";" in cleaned:
        category, region = [part.strip() for part in cleaned.split(";", 1)]
    elif "," in cleaned:
        category, region = [part.strip() for part in cleaned.split(",", 1)]
    else:
        category, region = cleaned, ""

    return SearchRequest(category=category, region=region)



