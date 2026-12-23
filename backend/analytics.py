"""Order-level reporting. All monetary sums use integer centavos until display."""

import sqlite3
from contextlib import closing, contextmanager


@contextmanager
def connect(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        yield db


def rows(db, sql, args=()):
    return [dict(r) for r in db.execute(sql, args)]


def value(db, sql, args=()):
    return db.execute(sql, args).fetchone()[0]


def pct(n, d):
    return 100 * n / d if d else 0.0


def change(current, previous):
    return pct(current - previous, previous) if previous else None


def selection(db, date_range="all", region="all", category="all"):
    # Each request gets a fresh read-only connection with a private temporary table.
    # A category selects matching orders. Bookings include only their matching lines.
    args, conditions = [], []
    if date_range != "all":
        conditions.append("substr(month,1,4)=?")
        args.append(date_range)
    if region != "all":
        conditions.append("region=?")
        args.append(region)
    if category != "all":
        conditions.append("id IN (SELECT id FROM lines WHERE category=?)")
        args.append(category)
    where = " AND ".join(conditions) or "1"
    db.execute(f"CREATE TEMP TABLE selected AS SELECT * FROM facts WHERE {where}", args)
    db.execute("CREATE UNIQUE INDEX selected_id ON selected(id)")
    if category != "all":
        db.execute(
            """WITH x AS (SELECT id,sum(price) p,sum(freight) f,count(*) u
                       FROM lines WHERE category=? GROUP BY id)
                    UPDATE selected SET price=p, freight=f, cents=p+f, units=u
                    FROM x WHERE selected.id=x.id""",
            (category,),
        )
    return {"date_range": date_range, "region": region, "category": category}


def states(db, total):
    result = rows(
        db,
        """SELECT state,region macro_region,count(*) orders,
        count(distinct buyer) unique_customers,sum(cents)/100.0 revenue_brl
        FROM selected GROUP BY state,region ORDER BY revenue_brl DESC,state""",
    )
    for item in result:
        item["revenue_share_pct"] = pct(item["revenue_brl"], total)
    return result


def options(db, sql):
    return [{"value": "all", "label": "All"}] + [
        {"value": k, "label": k.replace("_", " ").title()} for (k,) in db.execute(sql)
    ]


def overview(db, date_range="all", region="all", category="all"):
    filters = selection(db, date_range, region, category)
    n, delivered, measured, late, buyers, price, freight = db.execute("""
        SELECT count(*), coalesce(sum(status='delivered'),0),count(late),coalesce(sum(late),0),
        count(distinct buyer),coalesce(sum(price),0),coalesce(sum(freight),0) FROM selected""").fetchone()
    total = (price + freight) / 100
    regions = rows(
        db,
        """SELECT region macro_region,count(*) orders,sum(cents)/100.0 revenue_brl
                    FROM selected GROUP BY region ORDER BY revenue_brl DESC""",
    )
    for item in regions:
        item["revenue_share_pct"] = pct(item["revenue_brl"], total)
    statuses = rows(
        db,
        "SELECT status order_status,count(*) orders FROM selected GROUP BY status ORDER BY orders DESC",
    )
    for item in statuses:
        item["share_pct"] = pct(item["orders"], n)
    cats = rows(
        db,
        """SELECT category category_key,count(distinct id) orders,
        sum(l.price+l.freight)/100.0 revenue_brl FROM lines l JOIN selected USING(id)
        WHERE ?='all' OR category=? GROUP BY category ORDER BY revenue_brl DESC,category LIMIT 10""",
        (category, category),
    )
    for item in cats:
        item.update(
            category_label=item["category_key"].replace("_", " ").title(),
            share_pct=pct(item["revenue_brl"], total),
        )
    return {
        "filters_applied": filters,
        "filter_options": {
            "regions": options(db, "SELECT DISTINCT region FROM facts ORDER BY 1"),
            "date_ranges": options(
                db, "SELECT DISTINCT substr(month,1,4) FROM facts ORDER BY 1"
            ),
            "categories": options(db, "SELECT DISTINCT category FROM lines ORDER BY 1"),
        },
        "kpis": {
            "total_revenue_brl": total,
            "product_revenue_brl": price / 100,
            "freight_revenue_brl": freight / 100,
            "total_orders": n,
            "delivered_orders": delivered,
            "delivered_rate_pct": pct(delivered, n),
            "on_time_delivery_pct": pct(measured - late, measured),
            "unique_customers": buyers,
            "average_order_value_brl": total / n if n else 0,
            "revenue_delta_pct": None,
            "orders_delta_pct": None,
        },
        "revenue_trends": rows(
            db,
            """SELECT month,count(*) orders,sum(cents)/100.0 revenue_brl
                            FROM selected GROUP BY month ORDER BY month""",
        ),
        "top_categories": cats,
        "state_sales": states(db, total),
        "region_shares": regions,
        "order_statuses": statuses,
        "data_highlights": [
            {
                "title": "Gross bookings",
                "detail": "Item price plus freight across all selected statuses. Category filters retain only matching lines.",
            },
            {
                "title": "Delivery coverage",
                "detail": f"{measured:,} delivered orders have both dates. Rates with no eligible rows display as zero in this legacy view.",
            },
        ],
    }


def analytics(db, date_range="all", region="all"):
    filters = selection(db, date_range, region)
    filters.pop("category")
    items, shipping, avg_units = (
        db.execute("""SELECT coalesce(sum(price),0),coalesce(sum(freight),0),
                                     coalesce(avg(units),0) FROM selected""").fetchone()
    )
    quarters = rows(
        db,
        """SELECT substr(month,1,4)||'-Q'||((cast(substr(month,6) as integer)-1)/3+1) quarter,
                    sum(price)/100.0 product_revenue_brl,sum(freight)/100.0 freight_revenue_brl,
                    count(*) orders FROM selected GROUP BY quarter ORDER BY quarter""",
    )
    cats = rows(
        db,
        """SELECT category,count(distinct id) orders,sum(l.price+l.freight)/100.0 revenue_brl,
                   avg(l.price)/100.0 avg_price_brl,avg(stars) avg_review_score
                   FROM lines l JOIN selected USING(id) GROUP BY category ORDER BY revenue_brl DESC,category""",
    )
    buyers, ones = db.execute("""SELECT count(*),coalesce(sum(n=1),0) FROM
                     (SELECT buyer,count(*) n FROM selected GROUP BY buyer)""").fetchone()
    ratings = rows(
        db,
        """SELECT score review_score,count(*) count FROM reviews JOIN selected USING(id)
                      GROUP BY score ORDER BY score""",
    )
    count = sum(r["count"] for r in ratings)
    for r in ratings:
        r["share_pct"] = pct(r["count"], count)
    sales = states(db, (items + shipping) / 100)
    payments = rows(
        db,
        """SELECT method payment_type,count(*) transactions,sum(amount)/100.0 total_value_brl,
                    avg(installments) avg_installments FROM payments JOIN selected USING(id)
                    GROUP BY method ORDER BY total_value_brl DESC""",
    )
    paid, installments = (
        db.execute("""SELECT coalesce(sum(amount),0)/100.0,coalesce(avg(installments),0)
                              FROM payments JOIN selected USING(id)""").fetchone()
    )
    for p in payments:
        p["share_pct"] = pct(p["total_value_brl"], paid)
    regions = rows(
        db,
        """SELECT region macro_region,count(*) delivered_orders,avg(days) avg_delivery_days,
                   100*avg(late) late_sla_pct FROM selected WHERE late IS NOT NULL GROUP BY region""",
    )
    days, late = db.execute("""SELECT coalesce(avg(days),0),coalesce(100*avg(late),0)
                        FROM selected WHERE late IS NOT NULL""").fetchone()
    return {
        "filters_applied": filters,
        "sales_revenue": {
            "net_product_sales_brl": items / 100,
            "freight_revenue_brl": shipping / 100,
            "total_payment_brl": paid,
            "avg_items_per_order": avg_units,
            "quarterly_series": quarters,
            "yoy_growth_pct": None,
        },
        "products_categories": {"total_categories": len(cats), "categories": cats},
        "customer_behavior": {
            "unique_customers": buyers,
            "single_order_customers": ones,
            "repeat_customers": buyers - ones,
            "repeat_rate_pct": pct(buyers - ones, buyers),
            "single_order_share_pct": pct(ones, buyers),
            "mean_review_score": sum(r["review_score"] * r["count"] for r in ratings)
            / (count or 1),
            "five_star_share_pct": next(
                (r["share_pct"] for r in ratings if r["review_score"] == 5), 0
            ),
            "review_distribution": ratings,
        },
        "regional_performance": {"total_states": len(sales), "states": sales},
        "payment_methods": {
            "avg_installments_overall": installments,
            "methods": payments,
        },
        "delivery_performance": {
            "overall_avg_delivery_days": days,
            "overall_late_sla_pct": late,
            "regions": regions,
        },
    }
