"""Read-only SQLite evaluation. Reference SQL belongs only to evaluator process."""
from collections import Counter
from pathlib import Path
import sqlite3


def execute_readonly(path, sql, max_steps=200000, max_rows=10000):
    uri = Path(path).resolve().as_uri() + '?mode=ro&immutable=1'
    db = sqlite3.connect(uri, uri=True)
    try:
        db.execute('PRAGMA query_only=ON')
        allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION,
                   sqlite3.SQLITE_RECURSIVE}
        def authorize(action, arg1, arg2, database, source):
            if action == sqlite3.SQLITE_FUNCTION and str(arg2).lower() in {'load_extension', 'writefile', 'readfile'}:
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY
        db.set_authorizer(authorize)
        remaining = [max_steps]
        def progress():
            remaining[0] -= 1000
            return int(remaining[0] <= 0)
        db.set_progress_handler(progress, 1000)
        cursor = db.execute(sql)
        rows = cursor.fetchmany(max_rows+1)
        if len(rows) > max_rows:
            raise ValueError('Result exceeds frozen row cap')
        return rows
    finally:
        db.close()


def equivalent(actual, expected, ordered=False):
    """Exact cells, preserves duplicate multiplicities; columns keep their order.

    Numeric tolerance and column permutations are deliberately not inferred.
    A dataset-specific mapping must be frozen if such equivalence is desired.
    """
    return actual == expected if ordered else Counter(map(tuple, actual)) == Counter(map(tuple, expected))


def evaluate(path, candidate_sql, reference_sql, ordered=False):
    # An invalid reference is an infrastructure/data error, not model failure.
    expected = execute_readonly(path, reference_sql)
    try:
        actual = execute_readonly(path, candidate_sql)
        return {'executed': True, 'correct': equivalent(actual, expected, ordered)}
    except (sqlite3.Error, ValueError) as exc:
        return {'executed': False, 'correct': False, 'error': str(exc)}
