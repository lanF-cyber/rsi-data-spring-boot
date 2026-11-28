"""Keep report rows and calculation semantics stable while editing a delivered table."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from itertools import islice
import sqlite3
from statistics import fmean

import core

FACT_COLUMNS = ("metric_value", "source_id", "observed_at")
DETAIL_KEY_PREFIX = "__report_detail_"
MAX_ROWS = 250_000


class ReportError(ValueError):
    """A query or a table declaration could not be reconciled with the report."""


def records(database, sql, *, for_table=None):
    if not isinstance(sql, str) or not sql.strip():
        raise ReportError("A read-only SELECT is required.")
    try:
        with core.query(database, sql) as cursor:
            if cursor.description is None:
                raise ReportError("The statement did not produce a table.")
            columns = tuple(col[0] for col in cursor.description)
            if for_table is None:
                rows = cursor.fetchmany(MAX_ROWS + 1)
            else:
                if columns != for_table.keys + FACT_COLUMNS:
                    raise ReportError("Select the previous key aliases first, then metric_value, source_id, observed_at.")
                width = len(for_table.keys)
                relevant = (row for row in cursor if row[:width] in for_table.rows)
                rows = list(islice(relevant, MAX_ROWS + 1)) if for_table.rows else []
    except sqlite3.Error as exc:
        raise ReportError(f"SQLite rejected the query: {exc}") from None
    if len(rows) > MAX_ROWS:
        raise ReportError("Report or source records exceed the execution limit.")
    if len({column.casefold() for column in columns}) != len(columns):
        raise ReportError("Use a different alias for each query column.")
    return columns, rows


def key_for(values):
    key = tuple(values)
    if any(type(value) not in (int, str) or value == "" for value in key):
        raise ReportError("Row keys must contain nonempty SQLite integer or text values.")
    return key


@dataclass
class Table:
    database: str
    grain: str
    keys: tuple
    columns: tuple
    rows: dict
    scope_turn: int

    @classmethod
    def query(cls, database, declaration, history):
        keys = tuple(declaration["keys"])
        columns = tuple(declaration["columns"])
        scope_turn = declaration["scope_turn"]
        grain = declaration["grain"]
        if not isinstance(grain, str) or not grain.strip() or not keys or not columns:
            raise ReportError("Declare the meaning, keys, and visible columns of the previous table.")
        if type(scope_turn) is not int or not 1 <= scope_turn <= len(history):
            raise ReportError("The table scope must point to a previous user turn.")
        for aliases in (keys, columns):
            if (any(not isinstance(name, str) or not name.strip() for name in aliases)
                    or len(set(aliases)) != len(aliases)):
                raise ReportError("Keys and visible columns must each have unique nonempty names.")
        if set(keys) & set(FACT_COLUMNS) or any(name.startswith(DETAIL_KEY_PREFIX) for name in keys):
            raise ReportError("The previous table uses a reserved alias as a key.")
        actual, data = records(database, declaration["sql"])
        if not set(keys + columns).issubset(actual):
            raise ReportError("The previous query must select its declared keys and visible columns.")
        positions = {name: actual.index(name) for name in (*keys, *columns)}
        table = {}
        for row in data:
            key = key_for(row[positions[name]] for name in keys)
            if key in table:
                raise ReportError("The previous query yields more than one row for a declared key.")
            table[key] = tuple(core.json_cell(row[positions[name]]) for name in columns)
        return cls(database, grain, keys, columns, table, scope_turn)

    def metadata(self):
        return {"grain": self.grain, "keys": self.keys, "columns": self.columns,
                "rows": len(self.rows), "scope_turn": self.scope_turn}

    def save(self):
        return {"database": self.database, **self.metadata(), "keyed_rows": list(self.rows.items())}

    @classmethod
    def load(cls, saved):
        return cls(saved["database"], saved["grain"], tuple(saved["keys"]), tuple(saved["columns"]),
                   {tuple(key): tuple(row) for key, row in saved["keyed_rows"]}, saved["scope_turn"])


def facts_for(table, sql):
    _, rows = records(table.database, sql, for_table=table)
    result = defaultdict(list)
    seen = set()
    for row in rows:
        key = key_for(row[:-3])
        value, source, observed = row[-3:]
        identity = (*key, *key_for((source,)))
        if identity in seen:
            raise ReportError("The source query repeats a record for the same report key.")
        seen.add(identity)
        result[key].append((None if isinstance(value, str) and not value.strip() else value, observed, source))
    return result


def calculate(method, facts):
    values = [value for value, _, _ in facts if value is not None]
    if method == "count":
        return len(facts)
    if not facts:
        return None
    if method == "value":
        if len(facts) != 1:
            raise ReportError("This field has several records for one row. An aggregation or date is required.")
        return core.json_cell(facts[0][0])
    if method == "average":
        if any(type(value) not in (int, float) for value in values):
            raise ReportError("An average needs numeric values from the source.")
        return fmean(values) if values else None

    def order(stamp):
        if type(stamp) in (int, float):
            return stamp
        try:
            text = stamp[:-1] + "+00:00" if isinstance(stamp, str) and stamp.endswith("Z") else stamp
            value = datetime.fromisoformat(text)
            return value.replace(tzinfo=value.tzinfo or timezone.utc).timestamp()
        except (TypeError, ValueError, OverflowError, OSError):
            raise ReportError("The latest value requires a valid date or numeric timestamp.") from None

    if any(isinstance(stamp, str) for _, stamp, _ in facts) and not all(isinstance(stamp, str) for _, stamp, _ in facts):
        raise ReportError("Use one date or timestamp representation for the latest value.")
    ordered = [(order(stamp), value) for value, stamp, _ in facts]
    newest = max(stamp for stamp, _ in ordered)
    recent = [value for stamp, value in ordered if stamp == newest]
    if any(value != recent[0] for value in recent[1:]):
        raise ReportError("Source records disagree at the latest time. Specify how to break the tie.")
    return core.json_cell(recent[0])


def edit(table, plan):
    action = plan["action"]
    columns = tuple(plan["columns"])
    if not columns or len(set(columns)) != len(columns) or not set(columns).issubset(table.columns):
        raise ReportError("Select visible columns from the previous result.")
    if action == "add_column" and columns != table.columns:
        raise ReportError("Adding one column must preserve the existing visible columns in order.")
    if action == "select_columns":
        positions = [table.columns.index(name) for name in columns]
        rows = {key: tuple(row[pos] for pos in positions) for key, row in table.rows.items()}
        return Table(table.database, table.grain, table.keys, columns, rows, table.scope_turn), 0

    label = plan["label"].strip()
    if not label or label.casefold() in {name.casefold() for name in columns}:
        raise ReportError("Give the new column a distinct, descriptive label.")
    data = facts_for(table, plan["facts_sql"])
    positions = [table.columns.index(name) for name in columns]
    result = {}
    for key, prior in table.rows.items():
        visible = tuple(prior[pos] for pos in positions)
        facts = data.get(key, [])
        if action == "show_details":
            for value, _, source in facts:
                result[(*key, source)] = (*visible, core.json_cell(value))
        else:
            result[key] = (*visible, calculate(plan["method"], facts))
    added = (*columns, label)
    missing = len(table.rows) - sum(bool(facts) for facts in data.values())
    if action == "show_details":
        keys = (*table.keys, f"{DETAIL_KEY_PREFIX}{len(table.keys)}")
        return Table(table.database, plan["grain"], keys, added, result, table.scope_turn), missing
    if result.keys() != table.rows.keys():
        raise ReportError("The updated table has different row keys.")
    return Table(table.database, table.grain, table.keys, added, result, table.scope_turn), missing
