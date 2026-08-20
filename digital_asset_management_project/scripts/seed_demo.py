from pathlib import Path

from src.demo_data import seed_demo


BASE_DIR = Path(__file__).resolve().parents[1]
count = seed_demo(
    BASE_DIR / "data" / "assets.db",
    BASE_DIR / "storage",
)
print(f"Added demo assets: {count}")
