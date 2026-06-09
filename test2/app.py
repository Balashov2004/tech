import sys
from pathlib import Path

from supplier_bot.env_loader import load_env_file

load_env_file(Path(__file__).resolve().parent / '.env')

from supplier_bot.agent import format_agent_answer, format_debug_rag_results, run_supplier_agent
from supplier_bot.export import export_results_csv
from supplier_bot.formatters import format_results
from supplier_bot.models import SearchRequest
from supplier_bot.search import search_suppliers
from supplier_bot.telegram_bot import run_bot


def run_demo(args: list[str]) -> None:
    category = args[0] if args else "упаковка"
    region = args[1] if len(args) > 1 else "Москва"
    request = SearchRequest(category=category, region=region)
    print(format_results(search_suppliers(request), request))


def run_export(args: list[str]) -> None:
    category = args[0] if args else "упаковка"
    region = args[1] if len(args) > 1 else "Москва"
    request = SearchRequest(category=category, region=region)
    results = search_suppliers(request)
    path = export_results_csv(results, request)
    print(f"CSV export saved: {path}")


def run_rag(args: list[str]) -> None:
    query = " ".join(args).strip() or "нужна упаковка для кофейни в Москве с документами"
    print(format_debug_rag_results(query))


def run_ask(args: list[str]) -> None:
    query = " ".join(args).strip() or "нужна упаковка для кофейни в Москве с документами"
    print(format_agent_answer(run_supplier_agent(query)))


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "demo":
        run_demo(sys.argv[2:])
    elif len(sys.argv) > 1 and sys.argv[1] == "export":
        run_export(sys.argv[2:])
    elif len(sys.argv) > 1 and sys.argv[1] == "rag":
        run_rag(sys.argv[2:])
    elif len(sys.argv) > 1 and sys.argv[1] == "ask":
        run_ask(sys.argv[2:])
    else:
        run_bot()


if __name__ == "__main__":
    main()


