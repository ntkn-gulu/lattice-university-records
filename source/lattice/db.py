"""Database access.

Every query goes through run_query / run_one with a separate params tuple,
so values are always sent as parameters and never pasted into SQL text.

Transactions: one per request. The transaction is committed only when the
response status is below 400; any error response rolls everything back.
Code that must keep something even on a failed request (for example the
audit entry of a refused action) calls commit_now() on purpose.
"""
from flask import Flask, Response, current_app, g
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

POOL_KEY = "lattice_pool"


def init_db(app: Flask) -> None:
    conninfo = make_conninfo(**app.config["DB_CONNINFO"],
                             options="-c search_path=lattice -c timezone=Asia/Ho_Chi_Minh")
    app.extensions[POOL_KEY] = ConnectionPool(conninfo, min_size=1, max_size=5,
                                              kwargs={"row_factory": dict_row},
                                              open=False)
    app.after_request(finish_transaction)
    app.teardown_appcontext(release_connection)


def get_connection():
    """One connection (and one transaction) per request."""
    if "db_conn" not in g:
        pool: ConnectionPool = current_app.extensions[POOL_KEY]
        if pool.closed:
            pool.open(wait=True, timeout=5)
        g.db_conn = pool.getconn()
    return g.db_conn


def finish_transaction(response: Response) -> Response:
    conn = g.get("db_conn")
    if conn is not None:
        if response.status_code < 400:
            conn.commit()
        else:
            conn.rollback()                                # an error response changes nothing
    return response


def release_connection(error=None) -> None:
    conn = g.pop("db_conn", None)
    if conn is None:
        return
    conn.rollback()                                        # no-op after commit; safety net otherwise
    current_app.extensions[POOL_KEY].putconn(conn)


def commit_now() -> None:
    get_connection().commit()


def rollback_now() -> None:
    get_connection().rollback()


def run_query(sql: str, params: tuple = ()) -> list[dict]:
    with get_connection().cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall() if cur.description else []


def run_one(sql: str, params: tuple = ()) -> dict | None:
    rows = run_query(sql, params)
    return rows[0] if rows else None
