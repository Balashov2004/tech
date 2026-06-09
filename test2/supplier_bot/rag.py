import math
import re
from collections import Counter
from typing import Any

from supplier_bot.repository import load_suppliers

TOKEN_RE = re.compile(r"[a-zA-Zа-яА-Я0-9]+")
NORMAL_FORMS = {
    "москве": "москва", "москвы": "москва", "московской": "москва",
    "петербурге": "петербург", "санкт": "петербург",
    "екатеринбурге": "екатеринбург", "сибири": "сибирь", "уральский": "урал", "урале": "урал",
    "документами": "документы", "сертификатами": "сертификаты",
}

STOPWORDS = {
    "и", "в", "во", "на", "для", "по", "с", "со", "от", "до", "из", "или", "а", "но",
    "нужен", "нужна", "нужно", "поставщик", "поставщики", "найди", "подбери", "есть",
}

_INDEX: dict[str, Any] | None = None


def tokenize(text: str) -> list[str]:
    tokens = [item.lower().replace("ё", "е") for item in TOKEN_RE.findall(text)]
    tokens = [NORMAL_FORMS.get(item, item) for item in tokens]
    return [item for item in tokens if len(item) > 2 and item not in STOPWORDS]


def supplier_to_document(supplier: dict[str, Any]) -> str:
    parts = [
        supplier.get("name", ""),
        " ".join(supplier.get("categories", [])),
        supplier.get("city", ""),
        " ".join(supplier.get("regions", [])),
        supplier.get("work_region", ""),
        supplier.get("min_order", ""),
        supplier.get("price", ""),
        " ".join(supplier.get("certificates", [])),
        supplier.get("delivery", ""),
        supplier.get("notes", ""),
    ]
    return "\n".join(parts)


def build_index() -> dict[str, Any]:
    suppliers = load_suppliers()
    docs = [supplier_to_document(item) for item in suppliers]
    doc_tokens = [tokenize(doc) for doc in docs]

    document_frequency: Counter[str] = Counter()
    for tokens in doc_tokens:
        document_frequency.update(set(tokens))

    total_docs = len(docs)
    idf = {
        token: math.log((1 + total_docs) / (1 + freq)) + 1
        for token, freq in document_frequency.items()
    }

    vectors = [vectorize_tokens(tokens, idf) for tokens in doc_tokens]
    return {"suppliers": suppliers, "idf": idf, "vectors": vectors}


def get_index() -> dict[str, Any]:
    global _INDEX
    if _INDEX is None:
        _INDEX = build_index()
    return _INDEX


def vectorize_tokens(tokens: list[str], idf: dict[str, float]) -> dict[str, float]:
    counts = Counter(tokens)
    if not counts:
        return {}

    max_count = max(counts.values())
    return {
        token: (count / max_count) * idf.get(token, 1.0)
        for token, count in counts.items()
    }


def cosine(left: dict[str, float], right: dict[str, float]) -> float:
    if not left or not right:
        return 0.0

    common = set(left) & set(right)
    dot = sum(left[token] * right[token] for token in common)
    left_norm = math.sqrt(sum(value * value for value in left.values()))
    right_norm = math.sqrt(sum(value * value for value in right.values()))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return dot / (left_norm * right_norm)


def rag_search(query: str, top_k: int = 5) -> list[dict[str, Any]]:
    index = get_index()
    query_vector = vectorize_tokens(tokenize(query), index["idf"])
    scored = []

    query_norm = " ".join(tokenize(query))

    for supplier, vector in zip(index["suppliers"], index["vectors"]):
        similarity = cosine(query_vector, vector)
        if similarity <= 0:
            continue

        city_text = " ".join(tokenize(supplier.get("city", "")))
        region_values = [supplier.get("work_region", ""), *supplier.get("regions", [])]
        region_text = " ".join(tokenize(" ".join(region_values)))
        query_words = set(query_norm.split())
        city_matched = bool(query_words & set(city_text.split()))
        region_matched = bool(query_words & set(region_text.split()))
        if city_matched:
            similarity += 0.36
        elif region_matched:
            similarity += 0.14
        elif any(city_word in query_norm for city_word in ["москва", "петербург", "екатеринбург", "сибирь", "урал", "юфо", "цфо"]):
            similarity -= 0.06

        enriched = dict(supplier)
        enriched["rag_score"] = round(max(similarity, 0), 4)
        enriched["display_score"] = min(100, int(max(similarity, 0) * 100))
        enriched["city_match"] = city_matched
        enriched["reasons"] = ["найден через RAG-поиск по описанию, категориям, региону и условиям"]
        if city_matched:
            enriched["reasons"].append("находится в городе из запроса")
        elif region_matched:
            enriched["reasons"].append("учтен регион из запроса")
        scored.append(enriched)

    scored.sort(key=lambda item: (item.get("city_match", False), item["rag_score"]), reverse=True)
    return scored[:top_k]


def build_rag_context(results: list[dict[str, Any]]) -> str:
    blocks = []
    for index, supplier in enumerate(results, start=1):
        blocks.append(
            f"[{index}] {supplier['name']}\n"
            f"Категории: {', '.join(supplier['categories'])}\n"
            f"Город: {supplier['city']}\n"
            f"Регион: {supplier['work_region']}\n"
            f"MOQ: {supplier['min_order']}\n"
            f"Цена: {supplier['price']}\n"
            f"Документы: {', '.join(supplier.get('certificates', []))}\n"
            f"Доставка: {supplier['delivery']}\n"
            f"Контакты: {supplier['contacts']}\n"
            f"Сайт: {supplier['website']}\n"
            f"Заметка: {supplier['notes']}"
        )
    return "\n\n".join(blocks)




