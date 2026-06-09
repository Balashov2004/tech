import json
from typing import Any, TypedDict

from supplier_bot.formatters import supplier_card
from supplier_bot.llm import build_structured_output_prompt, generate_text, is_llm_enabled
from supplier_bot.rag import build_rag_context, rag_search


class SupplierAgentState(TypedDict, total=False):
    query: str
    results: list[dict[str, Any]]
    context: str
    raw_answer: str
    structured: dict[str, Any]
    used_llm: bool
    provider: str


def retrieve_suppliers(state: SupplierAgentState) -> SupplierAgentState:
    results = rag_search(state["query"], top_k=5)
    return {**state, "results": results, "context": build_rag_context(results)}


def generate_recommendation(state: SupplierAgentState) -> SupplierAgentState:
    if not state.get("results"):
        return {
            **state,
            "raw_answer": "Поставщики не найдены. Попробуйте расширить запрос.",
            "used_llm": False,
            "provider": "none",
        }

    if not is_llm_enabled():
        return {
            **state,
            "raw_answer": "LLM API не подключен, результат собран локально по RAG.",
            "used_llm": False,
            "provider": "none",
        }

    prompt = build_structured_output_prompt(state["query"], state["context"])
    try:
        raw_answer = generate_text(prompt)
        return {
            **state,
            "raw_answer": raw_answer,
            "used_llm": True,
            "provider": "openrouter",
        }
    except Exception as error:
        return {
            **state,
            "raw_answer": f"LLM недоступна, использован локальный RAG: {error}",
            "used_llm": False,
            "provider": "none",
        }


def parse_structured_output(state: SupplierAgentState) -> SupplierAgentState:
    raw_answer = state.get("raw_answer", "")
    if state.get("used_llm"):
        try:
            cleaned = raw_answer.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            parsed = normalize_structured_output(json.loads(cleaned), state.get("results", []))
            return {**state, "structured": parsed}
        except json.JSONDecodeError:
            pass

    return {**state, "structured": build_fallback_structured(state)}




def normalize_structured_output(data: dict[str, Any], rag_results: list[dict[str, Any]]) -> dict[str, Any]:
    suppliers = data.get("suppliers")
    if not isinstance(suppliers, list):
        data["suppliers"] = []
        return data

    by_name = {supplier["name"]: supplier for supplier in rag_results}
    normalized_suppliers = []
    for item in suppliers:
        name = str(item.get("name", "")).strip()
        source = by_name.get(name)
        if source is None:
            continue

        normalized_suppliers.append({
            "name": source["name"],
            "contacts": source["contacts"],
            "website": source["website"],
            "city": source["city"],
            "work_region": source["work_region"],
            "price": source["price"],
            "min_order": source["min_order"],
            "certificates": ", ".join(source.get("certificates", [])),
            "delivery": source["delivery"],
            "reason": item.get("reason") or "; ".join(source.get("reasons", [])),
        })

    if not normalized_suppliers:
        return build_fallback_structured({"query": data.get("query", ""), "results": rag_results})

    best_supplier = str(data.get("best_supplier", "")).strip()
    if best_supplier:
        normalized_suppliers.sort(
            key=lambda item: item["name"] == best_supplier,
            reverse=True,
        )
    else:
        data["best_supplier"] = normalized_suppliers[0]["name"]

    if data.get("best_supplier") not in {item["name"] for item in normalized_suppliers}:
        data["best_supplier"] = normalized_suppliers[0]["name"]

    data["suppliers"] = normalized_suppliers
    return data

def build_fallback_structured(state: SupplierAgentState) -> dict[str, Any]:
    suppliers = []
    for supplier in state.get("results", [])[:5]:
        suppliers.append({
            "name": supplier["name"],
            "contacts": supplier["contacts"],
            "website": supplier["website"],
            "city": supplier["city"],
            "work_region": supplier["work_region"],
            "price": supplier["price"],
            "min_order": supplier["min_order"],
            "certificates": ", ".join(supplier.get("certificates", [])),
            "delivery": supplier["delivery"],
            "reason": "; ".join(supplier.get("reasons", [])) or "подходит по RAG-сходству",
        })

    best_supplier = suppliers[0]["name"] if suppliers else "не найден"
    return {
        "query": state.get("query", ""),
        "summary": "Подборка построена по синтетической demo-базе поставщиков. Перед реальным заказом нужно проверить актуальность данных.",
        "best_supplier": best_supplier,
        "suppliers": suppliers,
        "next_steps": [
            "уточнить актуальную цену и наличие",
            "проверить документы и сертификаты",
            "сравнить сроки и стоимость доставки",
            "подтвердить минимальный объем заказа",
        ],
    }


def create_langgraph_agent():
    try:
        from langgraph.graph import END, StateGraph
    except ImportError:
        return None

    graph = StateGraph(SupplierAgentState)
    graph.add_node("retrieve", retrieve_suppliers)
    graph.add_node("generate", generate_recommendation)
    graph.add_node("structure", parse_structured_output)
    graph.set_entry_point("retrieve")
    graph.add_edge("retrieve", "generate")
    graph.add_edge("generate", "structure")
    graph.add_edge("structure", END)
    return graph.compile()


def run_supplier_agent(query: str) -> SupplierAgentState:
    initial_state: SupplierAgentState = {"query": query}
    app = create_langgraph_agent()
    if app is not None:
        return app.invoke(initial_state)

    state = retrieve_suppliers(initial_state)
    state = generate_recommendation(state)
    return parse_structured_output(state)


def format_agent_answer(state: SupplierAgentState) -> str:
    structured = state["structured"]
    lines = [
        f"Запрос: {structured.get('query', state.get('query', ''))}",
        f"LLM: {'подключена (' + state.get('provider', 'unknown') + ')' if state.get('used_llm') else 'не подключена, использован локальный RAG'}",
        f"Итог: {structured.get('summary', '')}",
        f"Лучший первый контакт: {structured.get('best_supplier', 'не найден')}",
        "",
        "Структурированная выдача:",
    ]

    for index, supplier in enumerate(structured.get("suppliers", []), start=1):
        lines.extend([
            f"{index}. {supplier.get('name', '')}",
            f"   Контакты: {supplier.get('contacts', '')}",
            f"   Сайт: {supplier.get('website', '')}",
            f"   Город/регион: {supplier.get('city', '')} / {supplier.get('work_region', '')}",
            f"   Цена: {supplier.get('price', '')}",
            f"   Минимальный заказ: {supplier.get('min_order', '')}",
            f"   Документы: {supplier.get('certificates', '')}",
            f"   Доставка: {supplier.get('delivery', '')}",
            f"   Почему подходит: {supplier.get('reason', '')}",
            "",
        ])

    next_steps = structured.get("next_steps", [])
    if next_steps:
        lines.append("Что уточнить перед заказом:")
        lines.extend(f"- {step}" for step in next_steps)

    return "\n".join(lines).strip()


def format_debug_rag_results(query: str) -> str:
    results = rag_search(query, top_k=5)
    if not results:
        return "RAG ничего не нашел."
    text = f"RAG search: {query}\n\n"
    text += "\n\n---\n\n".join(supplier_card(item, index + 1) for index, item in enumerate(results))
    return text




