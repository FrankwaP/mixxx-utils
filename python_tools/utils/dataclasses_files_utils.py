import sqlite3
from pathlib import Path

from .dataclasses_utils import Row, Table, TypeRow


def read_table(db_path: Path, query: str, row_type: type[TypeRow]) -> Table[TypeRow]:

    # https://www.zetcode.com/python/sqlite3-connection-row-factory/
    def dict_factory(cursor, row) -> Row:
        names = [column[0] for column in cursor.description]
        return row_type(**{name: row[index] for index, name in enumerate(names)})

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = dict_factory
        cursor = conn.cursor()
        results = cursor.execute(query)
        return Table(results.fetchall())


def open_table(
    db_path: Path, table_name: str, row_type: type[TypeRow]
) -> Table[TypeRow]:
    query = f"SELECT * FROM {table_name}"
    return read_table(db_path, query, row_type)


def _get_table_column_names(db_path: Path, table_name: str) -> list[str]:
    with sqlite3.connect(db_path) as connection:
        rows = connection.execute(
            "SELECT name FROM pragma_table_info(?) ORDER BY cid",
            (table_name,),
        ).fetchall()
    return [row[0] for row in rows]


def _check_db_table_and_table(
    db_path: Path,
    db_table_name: str,
    table: Table[TypeRow],
    set_cols: list[str],
    where_cols: list[str],
) -> None:

    assert isinstance(set_cols, list)
    assert isinstance(where_cols, list)

    cols_db = _get_table_column_names(db_path, db_table_name)
    cols_table = table.get_fields()
    assert set(cols_db) == set(cols_table)
    assert all(column in cols_db for column in set_cols + where_cols)


def update_db_with_table(
    db_path: Path,
    db_table_name: str,
    table: Table[TypeRow],
    set_cols: list[str],
    where_cols: list[str],
) -> None:

    if not table:
        return

    _check_db_table_and_table(db_path, db_table_name, table, set_cols, where_cols)

    sql = (
        f"UPDATE {db_table_name}"
        + " SET "
        + ", ".join(f"{column} = ?" for column in set_cols)
        + " WHERE "
        + " AND ".join(f"{column} = ?" for column in where_cols)
    )
    params = [
        [getattr(row, column) for column in set_cols]
        + [getattr(row, column) for column in where_cols]
        for row in table
    ]

    with sqlite3.connect(db_path) as connection:
        connection.executemany(sql, params)


def delete_rows_db_table(
    db_path: Path,
    db_table_name: str,
    table: Table[TypeRow],
    where_cols: list[str],
) -> None:

    if not table:
        return

    _check_db_table_and_table(db_path, db_table_name, table, [], where_cols)

    sql = (
        f"DELETE FROM {db_table_name}"
        + " WHERE "
        + " AND ".join(f"{column} = ?" for column in where_cols)
    )
    params = [[getattr(row, column) for column in where_cols] for row in table]

    with sqlite3.connect(db_path) as connection:
        connection.executemany(sql, params)
