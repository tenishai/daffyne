"""SQL refusal: daffyne sql must refuse anything that is not one SELECT/WITH."""
from __future__ import annotations

import pytest

from daffyne.sqlguard import validate_select


@pytest.mark.parametrize(
    "sql",
    [
        "select 1",
        "SELECT 1",
        "  select 1  ",
        "select count(*) from turns",
        "with t as (select 1 as a) select a from t",
        "with recursive r as (select 1) select * from r",
        "select * from turns where file like '%x%'",
    ],
)
def test_allowed(sql):
    assert validate_select(sql) is None


@pytest.mark.parametrize(
    "sql",
    [
        "delete from turns",
        "delete from turns where 1=1",
        "insert into turns values (1)",
        "update turns set text='x'",
        "create table x(a int)",
        "drop table turns",
        "attach 'x.db'",
        "detach x",
        "copy turns to '/tmp/x'",
        "pragma database_list",
        "vacuum",
        "explain select 1",
        "begin",
        "commit",
        "call some_function()",
        "set memory_limit='1GB'",
        "select 1; select 2",
        "select 1; -- trailing",
        "select 1 drop table turns",
    ],
)
def test_refused(sql):
    reason = validate_select(sql)
    assert isinstance(reason, str) and len(reason.splitlines()) == 1


def test_refusal_reason_is_one_line():
    for sql in ("insert into turns values (1)", "select 1; select 2"):
        reason = validate_select(sql)
        assert reason
        assert "\n" not in reason
