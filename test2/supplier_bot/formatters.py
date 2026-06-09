from typing import Any

from supplier_bot.models import SearchRequest


def supplier_card(supplier: dict[str, Any], position: int | None = None) -> str:
    title = f"{position}. {supplier['name']}" if position else supplier["name"]
    reasons = "; ".join(supplier.get("reasons", [])[:4]) or "подходит по базовым параметрам"
    certs = ", ".join(supplier.get("certificates", [])) or "не указаны"

    return (
        f"{title}\n"
        f"Оценка: {supplier.get('display_score', supplier.get('score', 0))} / 100\n"
        f"Категории: {', '.join(supplier['categories'][:5])}\n"
        f"Город: {supplier['city']}\n"
        f"Регион работы: {supplier['work_region']}\n"
        f"Минимальный заказ: {supplier['min_order']}\n"
        f"Цена: {supplier['price']}\n"
        f"Документы: {certs}\n"
        f"Доставка: {supplier['delivery']}\n"
        f"Контакты: {supplier['contacts']}\n"
        f"Сайт: {supplier['website']}\n"
        f"Источник: {supplier['source']}\n"
        f"Почему в выдаче: {reasons}\n"
        f"Комментарий: {supplier['notes']}"
    )


def build_decision_advice(results: list[dict[str, Any]]) -> str:
    best = results[0]
    advice = ["Кого проверить первым:"]
    advice.append(f"1) {best['name']} — лучший общий скоринг по запросу.")

    low_moq = next((item for item in results if "низкий или умеренный минимальный заказ" in item.get("reasons", [])), None)
    if low_moq and low_moq["id"] != best["id"]:
        advice.append(f"2) {low_moq['name']} — хороший вариант, если важен небольшой минимальный заказ.")

    used_ids = {best["id"]}
    if low_moq:
        used_ids.add(low_moq["id"])

    with_docs = next((item for item in results if item.get("certificates")), None)
    if with_docs and with_docs["id"] not in used_ids:
        advice.append(f"3) {with_docs['name']} — стоит рассмотреть из-за документов и сертификатов.")

    advice.append("Перед контактом стоит уточнить актуальную цену, остатки, сроки поставки и пакет документов.")
    return "\n".join(advice)


def format_results(results: list[dict[str, Any]], request: SearchRequest) -> str:
    if not results:
        return (
            "Поставщики не найдены. Попробуйте расширить категорию или убрать регион.\n"
            "Пример: /search упаковка; Москва"
        )

    header = f"Нашел поставщиков по запросу: {request.label}"
    cards = [supplier_card(item, index + 1) for index, item in enumerate(results)]
    return header + "\n\n" + "\n\n---\n\n".join(cards) + "\n\n" + build_decision_advice(results)


def split_message(text: str, limit: int = 3900) -> list[str]:
    if len(text) <= limit:
        return [text]

    chunks = []
    current = ""
    for block in text.split("\n\n"):
        if len(current) + len(block) + 2 > limit:
            chunks.append(current.strip())
            current = block
        else:
            current += "\n\n" + block
    if current.strip():
        chunks.append(current.strip())
    return chunks
