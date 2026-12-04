"""Seed stocks table from data/nifty50.csv. Safe to run multiple times."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import logging, csv
from pathlib import Path
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

from app.db.session import SessionLocal
from app.db.models.stock import Stock

CSV_PATH = Path(__file__).resolve().parent.parent / "data" / "nifty50.csv"


def seed():
    db = SessionLocal()
    try:
        added = 0
        with open(CSV_PATH, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                existing = db.query(Stock).filter_by(symbol=row["symbol"]).first()
                if existing:
                    continue
                stock = Stock(
                    symbol=row["symbol"],
                    display_symbol=row["display_symbol"],
                    company_name=row["company_name"],
                    sector=row["sector"] or None,
                    exchange=row["exchange"] or "NSE",
                    is_index=row["is_index"] == "1",
                    active=True,
                )
                db.add(stock)
                added += 1
        db.commit()
        logger.info("Seeded %d stocks.", added)
        print(f"Done — {added} new stocks inserted.")
    except Exception as e:
        db.rollback()
        logger.error("Seed failed: %s", e)
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()
