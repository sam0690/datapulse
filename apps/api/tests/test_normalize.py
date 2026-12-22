import pytest

from app.modules.incidents.normalize import fingerprint, normalize

CASES = [
    # PRD §9.1 worked example
    (
        'Task failed at 2026-12-20T03:14:07Z: relation "stg.orders_20261220" does not exist (line 42)',
        "task failed at <TS>: relation <VAL> does not exist (line <N>)",
    ),  # fmt: skip
    # timestamps in other shapes
    ("started 2026-12-20 03:14:07.123 +0100 ended 12/20/2026", "started <TS> ended <TS>"),
    ("deadline 03:14:07 passed", "deadline <TS> passed"),
    ("epoch 1766200447 and 1766200447123", "epoch <TS> and <TS>"),
    # ids
    ("Job 3f2504e0-4f89-11d3-9a0c-0305e82c3301 failed", "job <ID> failed"),
    ("run a1b2c3d4e5f6 crashed", "run <ID> crashed"),
    (
        "the deadbeef word is not an id when it has no digit",
        "the deadbeef word is not an id when it has no digit",
    ),
    # numbers, units glued on, versions inside identifiers survive
    ("Connection timed out after 368s", "connection timed out after <N>s"),
    ("batch of 12000 rows, 3.5 GB", "batch of <N> rows, <N> gb"),
    ("column in orders_v2 missing", "column in orders_v2 missing"),
    ("table orders_20261220 missing", "table orders_<N> missing"),
    (
        "NullPointerException at TransformJob.java:123",
        "nullpointerexception at transformjob.java:<N>",
    ),
    # status codes stay: 429 and 500 are different failures
    (
        "HTTP 429 Too Many Requests (retry-after 224s)",
        "http 429 too many requests (retry-after <N>s)",
    ),
    ("HTTP 500 from upstream", "http 500 from upstream"),
    ("sqlstate: 42P01 raised", "sqlstate: 42p01 raised"),
    # paths and uris
    ("cannot read /data/raw/2026/12/20/part-0001.parquet", "cannot read <PATH>"),
    (
        "failed to write s3://datapulse-raw/orders/dt=2026-12-20/x.csv now",
        "failed to write <PATH> now",
    ),
    (r"missing C:\jobs\load\config.yaml today", "missing <PATH> today"),
    # hosts
    ("connect to 10.0.3.17:5432 refused", "connect to <HOST> refused"),
    ("timeout connecting to warehouse-prod:5439", "timeout connecting to <HOST>"),
    ("dns lookup api.eu-west.crm.example.com failed", "dns lookup <HOST> failed"),
    # one-dot names (schema.table) are kept: they say what failed
    ("relation analytics.orders does not exist", "relation analytics.orders does not exist"),
    # quoted values
    ("Column \"discount_code\" not found in 'orders_v2'", "column <VAL> not found in <VAL>"),
    ("bad value `x y z` here", "bad value <VAL> here"),
    # whitespace and case
    ("  Foo   BAR\n\tbaz  ", "foo bar baz"),
    ("", ""),
    # plain text passes through
    (
        "permission denied for table payments_raw (user svc_etl)",
        "permission denied for table payments_raw (user svc_etl)",
    ),
]


@pytest.mark.parametrize("raw,expected", CASES)
def test_normalize(raw: str, expected: str) -> None:
    assert normalize(raw) == expected


@pytest.mark.parametrize("raw", [c[0] for c in CASES])
def test_idempotent(raw: str) -> None:
    once = normalize(raw)
    assert normalize(once) == once


def test_repeats_share_a_fingerprint() -> None:
    a = 'Task failed at 2026-12-20T03:14:07Z: relation "stg.orders_20261220" does not exist (line 42)'
    b = 'Task failed at 2026-12-21T03:15:55Z: relation "stg.orders_20261221" does not exist (line 97)'
    assert fingerprint(a) == fingerprint(b)
    assert len(fingerprint(a)) == 64


def test_different_failures_do_not() -> None:
    assert fingerprint("HTTP 429 from crm.api") != fingerprint("HTTP 500 from crm.api")
    assert fingerprint("permission denied for table a") != fingerprint(
        "permission denied for table b"
    )
