"""Build an order-grain database from the original Olist CSVs. No network access."""

import argparse
import csv
import sqlite3
import tempfile
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from . import DB, ROOT

REGIONS = {
    state: region
    for region, codes in {
        "North": "AC AP AM PA RO RR TO",
        "Northeast": "AL BA CE MA PB PE PI RN SE",
        "Central-West": "DF GO MS MT",
        "Southeast": "ES MG RJ SP",
        "South": "PR RS SC",
    }.items()
    for state in codes.split()
}

SCHEMA = """
CREATE TABLE buyers(id TEXT PRIMARY KEY, buyer TEXT NOT NULL, state TEXT NOT NULL, region TEXT NOT NULL);
CREATE TABLE orders(id TEXT PRIMARY KEY, customer TEXT REFERENCES buyers(id), status TEXT,
                    purchased TEXT, delivered TEXT, promised TEXT);
CREATE TABLE products(id TEXT PRIMARY KEY, category TEXT);
CREATE TABLE translations(category TEXT PRIMARY KEY, english TEXT);
CREATE TABLE items(id TEXT REFERENCES orders(id), line INTEGER, product TEXT REFERENCES products(id),
                   seller TEXT NOT NULL, price INTEGER NOT NULL, freight INTEGER NOT NULL, PRIMARY KEY(id,line));
CREATE TABLE payments(id TEXT REFERENCES orders(id), seq INTEGER, method TEXT, amount INTEGER,
                      installments INTEGER, PRIMARY KEY(id,seq));
CREATE TABLE reviews(id TEXT REFERENCES orders(id), score INTEGER CHECK (score BETWEEN 1 AND 5));
"""
# Sum price and freight in whole centavos BEFORE any payments or reviews are joined.
DERIVE = """
CREATE INDEX reviews_by_order ON reviews(id);
CREATE TABLE lines AS SELECT i.*, coalesce(t.english,p.category,'uncategorized') AS category
  FROM items i JOIN products p ON i.product=p.id LEFT JOIN translations t ON p.category=t.category;
CREATE INDEX lines_by_order ON lines(id);
CREATE INDEX lines_by_category ON lines(category,id);
CREATE TABLE facts AS
 WITH sums AS (SELECT id, sum(price) price, sum(freight) freight, count(*) units FROM items GROUP BY id),
 ratings AS (SELECT id,avg(score) stars FROM reviews GROUP BY id)
 SELECT o.id,b.buyer,b.state,b.region,o.status,o.purchased,substr(o.purchased,1,7) month,
        o.delivered,o.promised,coalesce(s.price,0) price,coalesce(s.freight,0) freight,
        coalesce(s.price+s.freight,0) cents,coalesce(s.units,0) units,ratings.stars,
        o.status='canceled' canceled,
        CASE WHEN o.status='delivered' AND o.delivered IS NOT NULL AND o.promised IS NOT NULL
          THEN o.delivered>o.promised END late,
        CASE WHEN o.status='delivered' THEN julianday(o.delivered)-julianday(o.purchased) END days
 FROM orders o JOIN buyers b ON o.customer=b.id
 LEFT JOIN sums s ON o.id=s.id LEFT JOIN ratings ON o.id=ratings.id;
CREATE UNIQUE INDEX fact_id ON facts(id);
CREATE INDEX fact_month ON facts(month);
CREATE INDEX fact_region ON facts(region);
CREATE INDEX fact_buyer ON facts(buyer);
-- Dedicated, identifier-free reporting tables available to generated SQL.
CREATE TABLE sales AS SELECT month,state,region,status,cents/100.0 bookings_brl,
 price/100.0 price_brl,freight/100.0 freight_brl,units,late,days AS delivery_days FROM facts;
CREATE TABLE categories AS SELECT month,category,status,sum(l.price+l.freight)/100.0 bookings_brl,
 count(*) units,count(DISTINCT l.id) orders FROM lines l JOIN facts f USING(id)
 GROUP BY month,category,status;
CREATE TABLE frequencies AS SELECT order_count,count(*) buyers FROM
 (SELECT buyer,count(*) order_count FROM facts GROUP BY buyer) GROUP BY order_count;
"""


def money(raw):
    value = Decimal(raw) * 100
    if not value.is_finite() or value < 0 or value != value.to_integral_value():
        raise ValueError("Expected a nonnegative price with at most two decimal places")
    return int(value)


def timestamp(raw):
    return datetime.fromisoformat(raw).isoformat(sep=" ") if raw else None


def required(value):
    if not value or not value.strip():
        raise ValueError("Required ID or date is missing")
    return value.strip()


# File, destination and the columns to extract. No review text, street addresses or coordinates.
FILES = [
    (
        "customers",
        "buyers",
        "customer_id customer_unique_id customer_state",
        lambda a, b, s: (required(a), required(b), s, REGIONS[s]),
    ),
    (
        "orders",
        "orders",
        "order_id customer_id order_status order_purchase_timestamp order_delivered_customer_date order_estimated_delivery_date",
        lambda a, b, s, p, d, e: (
            required(a),
            required(b),
            required(s),
            timestamp(required(p)),
            timestamp(d),
            timestamp(e),
        ),
    ),
    (
        "products",
        "products",
        "product_id product_category_name",
        lambda a, c: (required(a), c or None),
    ),
    (
        "product_category_name_translation",
        "translations",
        "product_category_name product_category_name_english",
        lambda c, e: (required(c), e or None),
    ),
    (
        "order_items",
        "items",
        "order_id order_item_id product_id seller_id price freight_value",
        lambda a, i, p, s, v, f: (
            required(a),
            int(i),
            required(p),
            required(s),
            money(v),
            money(f),
        ),
    ),
    (
        "order_payments",
        "payments",
        "order_id payment_sequential payment_type payment_value payment_installments",
        lambda a, i, m, v, n: (required(a), int(i), m, money(v), int(n)),
    ),
    (
        "order_reviews",
        "reviews",
        "order_id review_score",
        lambda a, v: (required(a), int(v)),
    ),
]


def populate(db, folder):
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript(SCHEMA)
    for name, table, cols, convert in FILES:
        path = folder / (
            name + ".csv" if table == "translations" else f"olist_{name}_dataset.csv"
        )
        with path.open(encoding="utf-8-sig", newline="") as f:
            rows = csv.DictReader(f)
            missing = set(cols.split()) - set(rows.fieldnames or [])
            if missing:
                raise ValueError(f"{path.name} missing fields {sorted(missing)}")
            try:
                width = len(cols.split()) + int(table == "buyers")
                placeholders = ",".join("?" * width)
                db.executemany(
                    f"INSERT INTO {table} VALUES ({placeholders})",
                    (convert(*(row[col] for col in cols.split())) for row in rows),
                )
            except Exception as exc:
                raise ValueError(
                    f"{path.name}, line {rows.line_num}. Check values, keys and duplicates."
                ) from exc
    db.executescript(DERIVE)
    n, total = db.execute("SELECT count(*),sum(cents) FROM facts").fetchone()
    if not n or n != db.execute("SELECT count(*) FROM orders").fetchone()[0]:
        raise ValueError("Every order must have one summary row")
    if (
        total
        != db.execute("SELECT coalesce(sum(price+freight),0) FROM items").fetchone()[0]
    ):
        raise ValueError("Item and order booking totals differ")
    return n, total


def build(folder, destination=DB):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        path = Path(temp) / "building.sqlite"
        db = sqlite3.connect(path)
        try:
            with db:
                result = populate(db, folder)
        finally:
            db.close()
        path.replace(destination)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=ROOT / "data" / "raw")
    count, cents = build(parser.parse_args().folder)
    print(
        f"{count:,} orders, R$ {cents / 100:,.2f} gross bookings. Database written to {DB}"
    )
