"""Rebuild the database from data/: uv run -m backend.seed"""

from backend.db import database_path, seed

if __name__ == "__main__":
    seed(database_path())
    print(f"Seeded {database_path()}")
