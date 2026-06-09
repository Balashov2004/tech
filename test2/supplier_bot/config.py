from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "data" / "suppliers.json"
EXPORTS_DIR = BASE_DIR / "exports"
API_URL = "https://api.telegram.org/bot{token}/{method}"
