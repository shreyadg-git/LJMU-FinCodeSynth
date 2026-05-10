"""Generate the FinCodeSynth synthetic finance NL-to-code dataset.

The generator creates public-safe synthetic records for thesis experimentation. It
also creates CSV fixtures and a SQLite database so SQL examples can be executed
for functional-correctness testing.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

REGIONS = ["North", "South", "East", "West", "Central"]
SEGMENTS = ["Retail", "Small Business", "Corporate", "Private Banking"]
CURRENCIES = ["USD", "GBP", "EUR"]
PRODUCT_CATEGORIES = ["Grocery", "Electronics", "Home", "Apparel", "Pharmacy", "Fuel"]
PAYMENT_METHODS = ["card", "cash", "wallet", "bank_transfer"]
CHANNELS = ["branch", "online", "mobile", "store"]
DESKS = ["Rates", "Credit", "Equities", "FX", "Commodities"]
ASSET_CLASSES = ["bond", "equity", "swap", "future", "option", "fx_spot"]
RATINGS = ["AAA", "AA", "A", "BBB", "BB", "B"]
COUNTRIES = ["US", "GB", "DE", "FR", "IN", "SG"]
REGULATIONS = ["MiFID II", "Dodd-Frank", "BCBS 239", "Basel III", "SOX"]


def rand_date(rng: random.Random, start: date = date(2024, 1, 1), end: date = date(2024, 12, 31)) -> str:
    delta = (end - start).days
    return (start + timedelta(days=rng.randint(0, delta))).isoformat()


def period(rng: random.Random) -> Tuple[str, str, str]:
    month = rng.randint(1, 10)
    start = date(2024, month, 1)
    end = date(2024, min(month + rng.randint(1, 2), 12), 28)
    label = f"from {start.isoformat()} to {end.isoformat()}"
    return start.isoformat(), end.isoformat(), label


def money(rng: random.Random, low: float, high: float) -> float:
    return round(rng.uniform(low, high), 2)


def write_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def build_raw_fixtures(root: Path, seed: int) -> None:
    rng = random.Random(seed)
    raw_dir = root / "data" / "raw" / "csv"
    raw_dir.mkdir(parents=True, exist_ok=True)

    customers = []
    for i in range(1, 501):
        customers.append({
            "customer_id": f"C{i:05d}",
            "segment": rng.choice(SEGMENTS),
            "region": rng.choice(REGIONS),
            "signup_date": rand_date(rng, date(2020, 1, 1), date(2024, 12, 31)),
            "risk_band": rng.choice(["low", "medium", "high"]),
        })
    write_csv(raw_dir / "customers.csv", customers)

    retail = []
    for i in range(1, 1501):
        gross = money(rng, 10, 5000)
        discount = money(rng, 0, gross * 0.2)
        cogs = money(rng, gross * 0.35, gross * 0.8)
        retail.append({
            "transaction_id": f"R{i:06d}",
            "transaction_date": rand_date(rng),
            "customer_id": rng.choice(customers)["customer_id"],
            "store_id": f"S{rng.randint(1, 75):03d}",
            "region": rng.choice(REGIONS),
            "product_category": rng.choice(PRODUCT_CATEGORIES),
            "gross_sales": gross,
            "net_sales": round(gross - discount, 2),
            "discount_amount": discount,
            "cogs": cogs,
            "payment_method": rng.choice(PAYMENT_METHODS),
            "currency": rng.choice(CURRENCIES),
            "channel": rng.choice(["store", "online", "mobile"]),
        })
    write_csv(raw_dir / "retail_transactions.csv", retail)

    accounts = []
    for i in range(1, 701):
        accounts.append({
            "account_id": f"A{i:05d}",
            "customer_id": rng.choice(customers)["customer_id"],
            "account_type": rng.choice(["checking", "savings", "credit", "brokerage"]),
            "open_date": rand_date(rng, date(2018, 1, 1), date(2024, 12, 31)),
            "balance": money(rng, 50, 250000),
            "currency": rng.choice(CURRENCIES),
            "status": rng.choice(["active", "inactive", "restricted"]),
            "branch_region": rng.choice(REGIONS),
        })
    write_csv(raw_dir / "bank_accounts.csv", accounts)

    acct_txns = []
    for i in range(1, 1801):
        acct_txns.append({
            "txn_id": f"T{i:06d}",
            "account_id": rng.choice(accounts)["account_id"],
            "transaction_date": rand_date(rng),
            "transaction_type": rng.choice(["deposit", "withdrawal", "transfer", "fee", "interest"]),
            "amount": money(rng, 1, 20000),
            "fee": money(rng, 0, 35),
            "channel": rng.choice(CHANNELS),
            "status": rng.choice(["posted", "pending", "reversed"]),
        })
    acct_txns.extend(acct_txns[:10])
    write_csv(raw_dir / "account_transactions.csv", acct_txns)

    trades = []
    instruments = [f"INS{i:04d}" for i in range(1, 151)]
    counterparties = [f"CP{i:04d}" for i in range(1, 101)]
    for i in range(1, 1601):
        trades.append({
            "trade_id": f"TR{i:06d}",
            "trade_date": rand_date(rng),
            "desk": rng.choice(DESKS),
            "instrument": rng.choice(instruments),
            "asset_class": rng.choice(ASSET_CLASSES),
            "notional": money(rng, 10000, 5000000),
            "pnl": money(rng, -100000, 150000),
            "counterparty_id": rng.choice(counterparties),
            "trader_id": f"U{rng.randint(1, 80):04d}",
            "status": rng.choice(["booked", "cancelled", "amended"]),
        })
    write_csv(raw_dir / "trades.csv", trades)

    prices = []
    for instr in instruments:
        current = money(rng, 5, 250)
        for m in range(1, 13):
            current = max(0.5, current + rng.uniform(-5, 5))
            prices.append({
                "price_date": date(2024, m, rng.randint(1, 28)).isoformat(),
                "instrument": instr,
                "close_price": round(current, 4),
                "volume": rng.randint(1000, 500000),
            })
    write_csv(raw_dir / "market_prices.csv", prices)

    ledger = []
    account_codes = ["4000", "4100", "5000", "5100", "6000", "6100", "7000"]
    departments = ["Finance", "Sales", "Operations", "Risk", "Technology"]
    for i in range(1, 1401):
        debit = money(rng, 0, 50000)
        credit = money(rng, 0, 50000)
        ledger.append({
            "entry_id": f"L{i:06d}",
            "entry_date": rand_date(rng),
            "account_code": rng.choice(account_codes),
            "department": rng.choice(departments),
            "cost_center": f"CC{rng.randint(1, 60):03d}",
            "debit": debit,
            "credit": credit,
            "currency": rng.choice(CURRENCIES),
            "journal_source": rng.choice(["manual", "system", "adjustment", "reversal"]),
        })
    write_csv(raw_dir / "ledger_entries.csv", ledger)

    exposures = []
    for i in range(1, 1301):
        ead = money(rng, 5000, 10000000)
        pd_val = round(rng.uniform(0.0005, 0.25), 5)
        lgd = round(rng.uniform(0.05, 0.75), 4)
        exposures.append({
            "exposure_id": f"E{i:06d}",
            "report_date": rand_date(rng),
            "counterparty_id": rng.choice(counterparties),
            "product": rng.choice(["loan", "swap", "bond", "letter_of_credit", "repo"]),
            "ead": ead,
            "lgd": lgd,
            "pd": pd_val,
            "rwa": round(ead * lgd * max(0.1, pd_val * 8), 2),
            "rating": rng.choice(RATINGS),
            "country": rng.choice(COUNTRIES),
        })
    write_csv(raw_dir / "exposures.csv", exposures)

    loans = []
    for i in range(1, 1001):
        principal = money(rng, 1000, 750000)
        loans.append({
            "loan_id": f"LN{i:06d}",
            "customer_id": rng.choice(customers)["customer_id"],
            "origination_date": rand_date(rng, date(2019, 1, 1), date(2024, 12, 31)),
            "maturity_date": rand_date(rng, date(2025, 1, 1), date(2035, 12, 31)),
            "principal": principal,
            "outstanding_balance": round(principal * rng.uniform(0.05, 1.0), 2),
            "interest_rate": round(rng.uniform(0.02, 0.18), 5),
            "delinquency_days": rng.choice([0, 0, 0, 7, 15, 30, 60, 90, 120]),
            "status": rng.choice(["current", "past_due", "default", "closed"]),
            "region": rng.choice(REGIONS),
        })
    write_csv(raw_dir / "loans.csv", loans)

    reports = []
    metrics = ["capital_ratio", "liquidity_coverage_ratio", "transaction_reporting_completeness", "large_exposure_limit"]
    for i in range(1, 501):
        metric_value = round(rng.uniform(0.1, 1.5), 4)
        threshold = round(rng.uniform(0.2, 1.0), 4)
        reports.append({
            "report_id": f"RR{i:06d}",
            "report_date": rand_date(rng),
            "regulation": rng.choice(REGULATIONS),
            "metric_name": rng.choice(metrics),
            "metric_value": metric_value,
            "threshold": threshold,
            "business_unit": rng.choice(["Retail Bank", "Markets", "Wealth", "Payments", "Treasury"]),
            "status": "breach" if metric_value > threshold else "within_limit",
        })
    write_csv(raw_dir / "regulatory_reports.csv", reports)

    db_path = root / "data" / "raw" / "finance_fixture.db"
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(db_path)
    try:
        for csv_file in raw_dir.glob("*.csv"):
            table = csv_file.stem
            with csv_file.open("r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                rows = list(reader)
                columns = reader.fieldnames or []
            quoted_cols = ", ".join([f'"{c}" TEXT' for c in columns])
            con.execute(f'DROP TABLE IF EXISTS "{table}"')
            con.execute(f'CREATE TABLE "{table}" ({quoted_cols})')
            placeholders = ", ".join(["?"] * len(columns))
            con.executemany(
                f'INSERT INTO "{table}" ({", ".join(columns)}) VALUES ({placeholders})',
                [[row[c] for c in columns] for row in rows],
            )
        con.commit()
    finally:
        con.close()


def schema_context(table: str, columns: List[str], joins: List[str] | None = None) -> Dict[str, Any]:
    return {"tables": [{"name": table, "columns": columns}], "joins": joins or []}


SQL_TABLES: Dict[str, Dict[str, Any]] = {
    "retail_transactions": {
        "date_col": "transaction_date",
        "metrics": ["gross_sales", "net_sales", "discount_amount", "cogs"],
        "groups": ["region", "product_category", "payment_method", "channel", "currency"],
        "columns": ["transaction_id", "transaction_date", "customer_id", "store_id", "region", "product_category", "gross_sales", "net_sales", "discount_amount", "cogs", "payment_method", "currency", "channel"],
    },
    "account_transactions": {
        "date_col": "transaction_date",
        "metrics": ["amount", "fee"],
        "groups": ["transaction_type", "channel", "status"],
        "columns": ["txn_id", "account_id", "transaction_date", "transaction_type", "amount", "fee", "channel", "status"],
    },
    "trades": {
        "date_col": "trade_date",
        "metrics": ["notional", "pnl"],
        "groups": ["desk", "asset_class", "counterparty_id", "status"],
        "columns": ["trade_id", "trade_date", "desk", "instrument", "asset_class", "notional", "pnl", "counterparty_id", "trader_id", "status"],
    },
    "ledger_entries": {
        "date_col": "entry_date",
        "metrics": ["debit", "credit"],
        "groups": ["account_code", "department", "cost_center", "journal_source", "currency"],
        "columns": ["entry_id", "entry_date", "account_code", "department", "cost_center", "debit", "credit", "currency", "journal_source"],
    },
    "exposures": {
        "date_col": "report_date",
        "metrics": ["ead", "lgd", "pd", "rwa"],
        "groups": ["rating", "country", "product"],
        "columns": ["exposure_id", "report_date", "counterparty_id", "product", "ead", "lgd", "pd", "rwa", "rating", "country"],
    },
    "loans": {
        "date_col": "origination_date",
        "metrics": ["principal", "outstanding_balance", "interest_rate", "delinquency_days"],
        "groups": ["region", "status"],
        "columns": ["loan_id", "customer_id", "origination_date", "maturity_date", "principal", "outstanding_balance", "interest_rate", "delinquency_days", "status", "region"],
    },
    "regulatory_reports": {
        "date_col": "report_date",
        "metrics": ["metric_value", "threshold"],
        "groups": ["regulation", "metric_name", "business_unit", "status"],
        "columns": ["report_id", "report_date", "regulation", "metric_name", "metric_value", "threshold", "business_unit", "status"],
    },
}


def generate_sql_record(idx: int, rng: random.Random) -> Dict[str, Any]:
    table = rng.choice(list(SQL_TABLES))
    meta = SQL_TABLES[table]
    date_col = meta["date_col"]
    metric = rng.choice(meta["metrics"])
    group = rng.choice(meta["groups"])
    start, end, label = period(rng)
    n = rng.randint(3, 10)
    threshold = rng.randint(30, 90)
    template = rng.choice([
        "sum_by_group", "avg_by_group", "top_n", "monthly_trend", "count_by_group",
        "having_threshold", "null_check", "distinct_count", "risk_rating", "loan_delinquency",
        "regulatory_breach", "join_accounts", "margin_by_region", "duplicates",
    ])

    if template == "sum_by_group":
        intent = f"Calculate total {metric.replace('_', ' ')} by {group.replace('_', ' ')} for {table.replace('_', ' ')} {label}."
        code = f"SELECT {group}, ROUND(SUM(CAST({metric} AS REAL)), 2) AS total_{metric} FROM {table} WHERE {date_col} BETWEEN '{start}' AND '{end}' GROUP BY {group} ORDER BY total_{metric} DESC;"
        task_type, difficulty = "aggregation", "basic"
    elif template == "avg_by_group":
        intent = f"Find the average {metric.replace('_', ' ')} by {group.replace('_', ' ')} {label}."
        code = f"SELECT {group}, ROUND(AVG(CAST({metric} AS REAL)), 4) AS average_{metric} FROM {table} WHERE {date_col} BETWEEN '{start}' AND '{end}' GROUP BY {group} ORDER BY average_{metric} DESC;"
        task_type, difficulty = "aggregation", "basic"
    elif template == "top_n":
        intent = f"Show the top {n} {group.replace('_', ' ')} values by total {metric.replace('_', ' ')} {label}."
        code = f"SELECT {group}, ROUND(SUM(CAST({metric} AS REAL)), 2) AS total_{metric} FROM {table} WHERE {date_col} BETWEEN '{start}' AND '{end}' GROUP BY {group} ORDER BY total_{metric} DESC LIMIT {n};"
        task_type, difficulty = "ranking", "basic"
    elif template == "monthly_trend":
        intent = f"Create a monthly trend of {metric.replace('_', ' ')} for {table.replace('_', ' ')} in 2024."
        code = f"SELECT strftime('%Y-%m', {date_col}) AS month, ROUND(SUM(CAST({metric} AS REAL)), 2) AS total_{metric} FROM {table} WHERE {date_col} BETWEEN '2024-01-01' AND '2024-12-31' GROUP BY month ORDER BY month;"
        task_type, difficulty = "time_series", "intermediate"
    elif template == "count_by_group":
        intent = f"Count records by {group.replace('_', ' ')} in {table.replace('_', ' ')} {label}."
        code = f"SELECT {group}, COUNT(*) AS record_count FROM {table} WHERE {date_col} BETWEEN '{start}' AND '{end}' GROUP BY {group} ORDER BY record_count DESC;"
        task_type, difficulty = "profiling", "basic"
    elif template == "having_threshold":
        intent = f"List {group.replace('_', ' ')} groups where total {metric.replace('_', ' ')} exceeds {threshold * 1000} {label}."
        code = f"SELECT {group}, ROUND(SUM(CAST({metric} AS REAL)), 2) AS total_{metric} FROM {table} WHERE {date_col} BETWEEN '{start}' AND '{end}' GROUP BY {group} HAVING SUM(CAST({metric} AS REAL)) > {threshold * 1000} ORDER BY total_{metric} DESC;"
        task_type, difficulty = "validation", "intermediate"
    elif template == "null_check":
        intent = f"Check how many rows have missing {metric.replace('_', ' ')} values in {table.replace('_', ' ')}."
        code = f"SELECT COUNT(*) AS missing_{metric}_rows FROM {table} WHERE {metric} IS NULL OR TRIM(CAST({metric} AS TEXT)) = '';"
        task_type, difficulty = "data_quality", "basic"
    elif template == "distinct_count":
        distinct_col = rng.choice(meta["groups"])
        intent = f"Count distinct {distinct_col.replace('_', ' ')} values by {group.replace('_', ' ')} {label}."
        code = f"SELECT {group}, COUNT(DISTINCT {distinct_col}) AS distinct_{distinct_col}_count FROM {table} WHERE {date_col} BETWEEN '{start}' AND '{end}' GROUP BY {group} ORDER BY distinct_{distinct_col}_count DESC;"
        task_type, difficulty = "profiling", "intermediate"
    elif template == "risk_rating":
        intent = f"Summarise expected exposure and risk weighted assets by rating {label}."
        code = f"SELECT rating, ROUND(SUM(CAST(ead AS REAL)), 2) AS total_ead, ROUND(AVG(CAST(pd AS REAL)), 5) AS average_pd, ROUND(SUM(CAST(rwa AS REAL)), 2) AS total_rwa FROM exposures WHERE report_date BETWEEN '{start}' AND '{end}' GROUP BY rating ORDER BY total_rwa DESC;"
        table = "exposures"
        meta = SQL_TABLES[table]
        task_type, difficulty = "risk_reporting", "advanced"
    elif template == "loan_delinquency":
        days = rng.choice([30, 60, 90])
        intent = f"Aggregate loans delinquent by more than {days} days by region."
        code = f"SELECT region, COUNT(*) AS overdue_loans, ROUND(SUM(CAST(outstanding_balance AS REAL)), 2) AS overdue_balance FROM loans WHERE CAST(delinquency_days AS REAL) > {days} GROUP BY region ORDER BY overdue_balance DESC;"
        table = "loans"
        meta = SQL_TABLES[table]
        task_type, difficulty = "risk_reporting", "intermediate"
    elif template == "regulatory_breach":
        intent = f"Find regulatory metrics where the reported value is above the threshold {label}."
        code = f"SELECT report_date, regulation, metric_name, business_unit, metric_value, threshold FROM regulatory_reports WHERE CAST(metric_value AS REAL) > CAST(threshold AS REAL) AND report_date BETWEEN '{start}' AND '{end}' ORDER BY report_date, regulation;"
        table = "regulatory_reports"
        meta = SQL_TABLES[table]
        task_type, difficulty = "regulatory_reporting", "intermediate"
    elif template == "join_accounts":
        intent = f"Join account transactions to accounts and calculate total transaction amount by account type {label}."
        code = f"SELECT a.account_type, ROUND(SUM(CAST(t.amount AS REAL)), 2) AS total_amount FROM account_transactions t JOIN bank_accounts a ON t.account_id = a.account_id WHERE t.transaction_date BETWEEN '{start}' AND '{end}' GROUP BY a.account_type ORDER BY total_amount DESC;"
        return {
            "id": f"sql_{idx:05d}",
            "source": "synthetic_finance_templates_v1",
            "language": "sql",
            "domain": "finance",
            "task_type": "joining",
            "difficulty": "advanced",
            "intent": intent,
            "rewritten_intent": intent,
            "schema_id": "banking_join",
            "schema_context": {"tables": [
                {"name": "account_transactions", "columns": SQL_TABLES["account_transactions"]["columns"]},
                {"name": "bank_accounts", "columns": ["account_id", "customer_id", "account_type", "open_date", "balance", "currency", "status", "branch_region"]},
            ], "joins": ["account_transactions.account_id = bank_accounts.account_id"]},
            "code": code,
            "tags": ["finance", "sql", "joining", "advanced"],
        }
    elif template == "margin_by_region":
        intent = f"Compute gross margin ratio by region for retail transactions {label}."
        code = f"SELECT region, ROUND((SUM(CAST(gross_sales AS REAL)) - SUM(CAST(cogs AS REAL))) / NULLIF(SUM(CAST(gross_sales AS REAL)), 0), 4) AS gross_margin_ratio FROM retail_transactions WHERE transaction_date BETWEEN '{start}' AND '{end}' GROUP BY region ORDER BY gross_margin_ratio DESC;"
        table = "retail_transactions"
        meta = SQL_TABLES[table]
        task_type, difficulty = "financial_calculation", "advanced"
    else:
        intent = "Find possible duplicate account transactions by account, amount and date."
        code = "SELECT account_id, amount, transaction_date, COUNT(*) AS duplicate_count FROM account_transactions GROUP BY account_id, amount, transaction_date HAVING COUNT(*) > 1 ORDER BY duplicate_count DESC;"
        table = "account_transactions"
        meta = SQL_TABLES[table]
        task_type, difficulty = "data_quality", "intermediate"

    return {
        "id": f"sql_{idx:05d}",
        "source": "synthetic_finance_templates_v1",
        "language": "sql",
        "domain": "finance",
        "task_type": task_type,
        "difficulty": difficulty,
        "intent": intent,
        "rewritten_intent": intent,
        "schema_id": table,
        "schema_context": schema_context(table, meta["columns"]),
        "code": code,
        "tags": ["finance", "sql", task_type, difficulty],
    }


PYTHON_FILES = {
    "retail_transactions": "data/raw/csv/retail_transactions.csv",
    "account_transactions": "data/raw/csv/account_transactions.csv",
    "bank_accounts": "data/raw/csv/bank_accounts.csv",
    "trades": "data/raw/csv/trades.csv",
    "ledger_entries": "data/raw/csv/ledger_entries.csv",
    "exposures": "data/raw/csv/exposures.csv",
    "loans": "data/raw/csv/loans.csv",
    "regulatory_reports": "data/raw/csv/regulatory_reports.csv",
}


def generate_python_record(idx: int, rng: random.Random) -> Dict[str, Any]:
    template = rng.choice([
        "load_clean_group", "date_filter", "merge_accounts", "pivot_retail", "margin_calc",
        "null_profile", "top_n", "ledger_net", "risk_bucket", "loan_delinquency", "reg_breach",
        "clip_outliers", "standardize_columns", "deduplicate",
    ])
    start, end, label = period(rng)
    n = rng.randint(3, 10)

    if template == "load_clean_group":
        group = rng.choice(["region", "product_category", "channel", "payment_method"])
        metric = rng.choice(["net_sales", "gross_sales", "discount_amount"])
        intent = f"Load retail transactions, drop missing {metric.replace('_', ' ')} values and aggregate {metric.replace('_', ' ')} by {group.replace('_', ' ')}."
        code = f'''import pandas as pd

transactions = pd.read_csv("{PYTHON_FILES['retail_transactions']}", parse_dates=["transaction_date"])
clean = transactions.dropna(subset=["{metric}", "{group}"])
result = (clean.groupby("{group}", as_index=False)["{metric}"]
          .sum()
          .rename(columns={{"{metric}": "total_{metric}"}})
          .sort_values("total_{metric}", ascending=False))'''
        schema_id, task_type, difficulty = "retail_transactions", "aggregation", "basic"
    elif template == "date_filter":
        metric = rng.choice(["amount", "fee"])
        intent = f"Filter account transactions {label} and calculate total {metric.replace('_', ' ')} by transaction type."
        code = f'''import pandas as pd

transactions = pd.read_csv("{PYTHON_FILES['account_transactions']}", parse_dates=["transaction_date"])
mask = transactions["transaction_date"].between(pd.Timestamp("{start}"), pd.Timestamp("{end}"))
result = (transactions.loc[mask]
          .groupby("transaction_type", as_index=False)["{metric}"]
          .sum()
          .rename(columns={{"{metric}": "total_{metric}"}}))'''
        schema_id, task_type, difficulty = "account_transactions", "filtering", "basic"
    elif template == "merge_accounts":
        intent = f"Merge accounts with transactions and summarise transaction amount by account type {label}."
        code = f'''import pandas as pd

transactions = pd.read_csv("{PYTHON_FILES['account_transactions']}", parse_dates=["transaction_date"])
accounts = pd.read_csv("{PYTHON_FILES['bank_accounts']}", parse_dates=["open_date"])
mask = transactions["transaction_date"].between(pd.Timestamp("{start}"), pd.Timestamp("{end}"))
merged = transactions.loc[mask].merge(accounts[["account_id", "account_type", "branch_region"]], on="account_id", how="left")
result = merged.groupby(["account_type", "branch_region"], as_index=False)["amount"].sum()'''
        schema_id, task_type, difficulty = "banking_join", "joining", "advanced"
    elif template == "pivot_retail":
        intent = "Create a monthly pivot of net sales by product category for retail transactions."
        code = f'''import pandas as pd

transactions = pd.read_csv("{PYTHON_FILES['retail_transactions']}", parse_dates=["transaction_date"])
transactions["month"] = transactions["transaction_date"].dt.to_period("M").astype(str)
result = transactions.pivot_table(index="month", columns="product_category", values="net_sales", aggfunc="sum", fill_value=0).reset_index()'''
        schema_id, task_type, difficulty = "retail_transactions", "reshaping", "intermediate"
    elif template == "margin_calc":
        intent = "Calculate gross margin and gross margin ratio by region from retail transactions."
        code = f'''import pandas as pd

transactions = pd.read_csv("{PYTHON_FILES['retail_transactions']}")
summary = transactions.groupby("region", as_index=False).agg(gross_sales=("gross_sales", "sum"), cogs=("cogs", "sum"))
summary["gross_margin"] = summary["gross_sales"] - summary["cogs"]
summary["gross_margin_ratio"] = summary["gross_margin"] / summary["gross_sales"].replace(0, pd.NA)
result = summary.sort_values("gross_margin_ratio", ascending=False)'''
        schema_id, task_type, difficulty = "retail_transactions", "financial_calculation", "advanced"
    elif template == "null_profile":
        table = rng.choice(list(PYTHON_FILES))
        intent = f"Create a missing-value profile for the {table.replace('_', ' ')} dataset."
        code = f'''import pandas as pd

df = pd.read_csv("{PYTHON_FILES[table]}")
result = (df.isna().sum()
          .reset_index()
          .rename(columns={{"index": "column", 0: "missing_count"}})
          .sort_values("missing_count", ascending=False))'''
        schema_id, task_type, difficulty = table, "data_quality", "basic"
    elif template == "top_n":
        intent = f"Find the top {n} counterparties by trade notional."
        code = f'''import pandas as pd

trades = pd.read_csv("{PYTHON_FILES['trades']}", parse_dates=["trade_date"])
result = (trades.groupby("counterparty_id", as_index=False)["notional"]
          .sum()
          .rename(columns={{"notional": "total_notional"}})
          .nlargest({n}, "total_notional"))'''
        schema_id, task_type, difficulty = "trades", "ranking", "basic"
    elif template == "ledger_net":
        intent = "Calculate net ledger movement by department and account code."
        code = f'''import pandas as pd

ledger = pd.read_csv("{PYTHON_FILES['ledger_entries']}", parse_dates=["entry_date"])
ledger["net_movement"] = ledger["debit"] - ledger["credit"]
result = ledger.groupby(["department", "account_code"], as_index=False)["net_movement"].sum()'''
        schema_id, task_type, difficulty = "ledger_entries", "financial_calculation", "intermediate"
    elif template == "risk_bucket":
        intent = "Bucket exposure at default into low, medium and high bands and summarise risk weighted assets."
        code = f'''import pandas as pd

exposures = pd.read_csv("{PYTHON_FILES['exposures']}", parse_dates=["report_date"])
exposures["ead_bucket"] = pd.cut(exposures["ead"], bins=[0, 100000, 1000000, float("inf")], labels=["low", "medium", "high"])
result = exposures.groupby(["ead_bucket", "rating"], observed=True, as_index=False)["rwa"].sum()'''
        schema_id, task_type, difficulty = "exposures", "risk_reporting", "advanced"
    elif template == "loan_delinquency":
        days = rng.choice([30, 60, 90])
        intent = f"Summarise outstanding loan balance by region for loans delinquent more than {days} days."
        code = f'''import pandas as pd

loans = pd.read_csv("{PYTHON_FILES['loans']}", parse_dates=["origination_date", "maturity_date"])
overdue = loans.loc[loans["delinquency_days"] > {days}]
result = overdue.groupby("region", as_index=False)["outstanding_balance"].sum().sort_values("outstanding_balance", ascending=False)'''
        schema_id, task_type, difficulty = "loans", "risk_reporting", "intermediate"
    elif template == "reg_breach":
        intent = "Identify regulatory report rows where metric value is greater than threshold."
        code = f'''import pandas as pd

reports = pd.read_csv("{PYTHON_FILES['regulatory_reports']}", parse_dates=["report_date"])
result = reports.loc[reports["metric_value"] > reports["threshold"], ["report_date", "regulation", "metric_name", "business_unit", "metric_value", "threshold"]]'''
        schema_id, task_type, difficulty = "regulatory_reports", "regulatory_reporting", "intermediate"
    elif template == "clip_outliers":
        metric = rng.choice(["amount", "fee"])
        intent = f"Cap extreme {metric.replace('_', ' ')} values in account transactions at the first and ninety-ninth percentiles."
        code = f'''import pandas as pd

transactions = pd.read_csv("{PYTHON_FILES['account_transactions']}")
lower, upper = transactions["{metric}"].quantile([0.01, 0.99])
transactions["{metric}_capped"] = transactions["{metric}"].clip(lower=lower, upper=upper)
result = transactions'''
        schema_id, task_type, difficulty = "account_transactions", "cleaning", "intermediate"
    elif template == "standardize_columns":
        table = rng.choice(list(PYTHON_FILES))
        intent = f"Standardise column names in the {table.replace('_', ' ')} file to lower snake case."
        code = f'''import pandas as pd

df = pd.read_csv("{PYTHON_FILES[table]}")
df.columns = (df.columns.str.strip().str.lower().str.replace(" ", "_", regex=False))
result = df'''
        schema_id, task_type, difficulty = table, "cleaning", "basic"
    else:
        intent = "Remove duplicate account transactions based on account, amount and transaction date."
        code = f'''import pandas as pd

transactions = pd.read_csv("{PYTHON_FILES['account_transactions']}", parse_dates=["transaction_date"])
result = transactions.drop_duplicates(subset=["account_id", "amount", "transaction_date"], keep="first")'''
        schema_id, task_type, difficulty = "account_transactions", "data_quality", "basic"

    columns = SQL_TABLES.get(schema_id, SQL_TABLES["retail_transactions"])["columns"] if schema_id in SQL_TABLES else []
    schema = {"tables": [{"name": schema_id, "columns": columns}], "joins": []}
    if schema_id == "banking_join":
        schema = {"tables": [
            {"name": "account_transactions", "columns": SQL_TABLES["account_transactions"]["columns"]},
            {"name": "bank_accounts", "columns": ["account_id", "customer_id", "account_type", "open_date", "balance", "currency", "status", "branch_region"]},
        ], "joins": ["account_transactions.account_id = bank_accounts.account_id"]}

    return {
        "id": f"py_{idx:05d}",
        "source": "synthetic_finance_templates_v1",
        "language": "python",
        "domain": "finance",
        "task_type": task_type,
        "difficulty": difficulty,
        "intent": intent,
        "rewritten_intent": intent,
        "schema_id": schema_id,
        "schema_context": schema,
        "code": code,
        "tags": ["finance", "python", "pandas", task_type, difficulty],
    }


def write_jsonl(path: Path, records: Iterable[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def split_records(records: List[Dict[str, Any]], rng: random.Random) -> Dict[str, List[Dict[str, Any]]]:
    shuffled = records[:]
    rng.shuffle(shuffled)
    n = len(shuffled)
    train_end = int(n * 0.70)
    val_end = int(n * 0.85)
    return {"train": shuffled[:train_end], "validation": shuffled[train_end:val_end], "test": shuffled[val_end:]}


def write_metadata(root: Path, all_records: List[Dict[str, Any]], seed: int) -> None:
    counts: Dict[str, Any] = {"total_records": len(all_records), "seed": seed, "by_language": {}, "by_task_type": {}, "by_difficulty": {}}
    for rec in all_records:
        counts["by_language"][rec["language"]] = counts["by_language"].get(rec["language"], 0) + 1
        counts["by_task_type"][rec["task_type"]] = counts["by_task_type"].get(rec["task_type"], 0) + 1
        counts["by_difficulty"][rec["difficulty"]] = counts["by_difficulty"].get(rec["difficulty"], 0) + 1
    (root / "data" / "processed" / "dataset_metadata.json").write_text(json.dumps(counts, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic FinCodeSynth dataset and fixtures.")
    parser.add_argument("--output-dir", type=Path, default=Path("."), help="Project root output directory")
    parser.add_argument("--sql-count", type=int, default=5000)
    parser.add_argument("--python-count", type=int, default=3000)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    root = args.output_dir.resolve()
    rng = random.Random(args.seed)
    build_raw_fixtures(root, args.seed)

    sql_records = [generate_sql_record(i + 1, rng) for i in range(args.sql_count)]
    python_records = [generate_python_record(i + 1, rng) for i in range(args.python_count)]
    all_records = sql_records + python_records

    write_jsonl(root / "data" / "processed" / "fincode_sql.jsonl", sql_records)
    write_jsonl(root / "data" / "processed" / "fincode_python.jsonl", python_records)
    write_jsonl(root / "data" / "processed" / "fincode_all.jsonl", all_records)

    for split_name, split_data in split_records(all_records, random.Random(args.seed + 1)).items():
        write_jsonl(root / "data" / "splits" / f"{split_name}.jsonl", split_data)
    write_metadata(root, all_records, args.seed)
    print(f"Generated {len(sql_records)} SQL records and {len(python_records)} Python records in {root}")


if __name__ == "__main__":
    main()
