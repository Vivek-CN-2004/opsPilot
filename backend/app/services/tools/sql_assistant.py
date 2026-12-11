"""Read-only NL-to-SQL generator, AST/keyword validator, and safe executor."""

import re
import time
import uuid

from fastapi import status
from sqlalchemy import Uuid, bindparam, select, text
from sqlalchemy.orm import Session

from app.core.exceptions import OpsPilotError
from app.models.tools import BizCustomer, BizInvoice, ToolRun
from app.models.user import User
from app.services.audit_service import record_audit_event

ALLOWLISTED_TABLES = {"biz_customers", "biz_invoices"}
FORBIDDEN_KEYWORDS = {
    "insert", "update", "delete", "drop", "alter", "truncate", "create",
    "grant", "revoke", "copy", "attach", "detach", "pragma", "exec", "execute",
    "call", "replace", "merge", "vacuum", "into",
}


def seed_business_sample_data(db: Session, workspace_id: uuid.UUID) -> None:
    """Idempotently seed synthetic customer and invoice data for a workspace."""
    existing = db.scalar(select(BizCustomer.id).where(BizCustomer.workspace_id == workspace_id))
    if existing:
        return

    c1 = BizCustomer(
        workspace_id=workspace_id,
        name="Acme Enterprise",
        tier="Enterprise",
        region="North America",
        annual_contract_value=145000.0,
    )
    c2 = BizCustomer(
        workspace_id=workspace_id,
        name="Globex Cloud",
        tier="Growth",
        region="Europe",
        annual_contract_value=68000.0,
    )
    c3 = BizCustomer(
        workspace_id=workspace_id,
        name="Initech Logistics",
        tier="Enterprise",
        region="APAC",
        annual_contract_value=112000.0,
    )
    db.add_all([c1, c2, c3])
    db.flush()

    db.add_all(
        [
            BizInvoice(
                workspace_id=workspace_id,
                customer_id=c1.id,
                invoice_number="INV-2026-101",
                amount=48500.0,
                status="paid",
                issued_date="2026-10-15",
            ),
            BizInvoice(
                workspace_id=workspace_id,
                customer_id=c2.id,
                invoice_number="INV-2026-102",
                amount=22500.0,
                status="pending",
                issued_date="2026-11-01",
            ),
            BizInvoice(
                workspace_id=workspace_id,
                customer_id=c3.id,
                invoice_number="INV-2026-103",
                amount=37400.0,
                status="paid",
                issued_date="2026-11-20",
            ),
        ]
    )
    db.commit()


def validate_readonly_sql(raw_sql: str) -> str:
    """Validate SQL strictly as a single read-only SELECT over allowlisted tables."""
    sql = raw_sql.strip().rstrip(";").strip()
    if not sql:
        raise OpsPilotError(
            message="SQL query cannot be empty.",
            code="unsafe_sql",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if ";" in sql or "--" in sql or "/*" in sql or "*/" in sql:
        raise OpsPilotError(
            message="Multiple statements and SQL comments are blocked for safety.",
            code="unsafe_sql",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    lowered = sql.lower()
    if not lowered.startswith("select "):
        raise OpsPilotError(
            message="Only read-only SELECT statements are permitted.",
            code="unsafe_sql",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    tokens = set(re.findall(r"\b[a-z_][a-z0-9_]*\b", lowered))
    blocked_found = tokens & FORBIDDEN_KEYWORDS
    if blocked_found:
        raise OpsPilotError(
            message=f"Forbidden SQL keyword(s) detected: {', '.join(sorted(blocked_found))}.",
            code="unsafe_sql",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    referenced_tables = re.findall(r"\b(?:from|join)\s+([a-z_][a-z0-9_\.]*)", lowered)
    if not referenced_tables:
        raise OpsPilotError(
            message="SELECT query must reference an allowlisted table.",
            code="unsafe_sql",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    for tbl in referenced_tables:
        clean_tbl = tbl.split(".")[-1]
        if clean_tbl not in ALLOWLISTED_TABLES:
            raise OpsPilotError(
                message=f"Table '{clean_tbl}' is not allowlisted for SQL Assistant.",
                code="unsafe_sql",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

    if not re.search(r"\blimit\s+\d+\b", lowered):
        sql = f"{sql} LIMIT 50"
    else:
        limit_val = int(re.search(r"\blimit\s+(\d+)\b", lowered).group(1))
        if limit_val > 100:
            raise OpsPilotError(
                message="LIMIT cannot exceed 100 rows.",
                code="unsafe_sql",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
    return sql


def generate_readonly_sql(question: str) -> tuple[str, str]:
    """Translate a natural-language business question into a validated read-only SQL query."""
    q = question.lower()
    if "invoice" in q or "pending" in q or "paid" in q:
        sql = (
            "SELECT i.invoice_number, c.name AS customer_name, i.amount, i.status, i.issued_date "
            "FROM biz_invoices i "
            "JOIN biz_customers c ON i.customer_id = c.id "
            "ORDER BY i.issued_date DESC LIMIT 25"
        )
        explanation = "Lists recent workspace invoices joined with customer names."
    elif "revenue" in q or "total" in q or "sum" in q or "tier" in q:
        sql = (
            "SELECT tier, COUNT(*) AS customer_count, SUM(annual_contract_value) AS total_acv "
            "FROM biz_customers "
            "GROUP BY tier ORDER BY total_acv DESC LIMIT 25"
        )
        explanation = "Aggregates customer counts and total annual contract value by tier."
    else:
        sql = (
            "SELECT name, tier, region, annual_contract_value "
            "FROM biz_customers "
            "ORDER BY annual_contract_value DESC LIMIT 25"
        )
        explanation = "Lists workspace customers ordered by annual contract value."

    return validate_readonly_sql(sql), explanation


_SQL_CLAUSE_KEYWORDS = {
    "where", "join", "inner", "left", "right", "full", "cross",
    "on", "group", "order", "having", "limit", "union",
}


def _scope_sql_to_workspace(sql: str) -> str:
    """Wrap allowlisted table references with a bound workspace_id filter."""

    def _replace(match: re.Match[str]) -> str:
        table = match.group(1)
        alias = match.group(3)
        if alias and alias.lower() not in _SQL_CLAUSE_KEYWORDS:
            return f"(SELECT * FROM {table} WHERE workspace_id = :ws_id) AS {alias}"
        trailing = match.group(2) or ""
        return f"(SELECT * FROM {table} WHERE workspace_id = :ws_id) AS {table}{trailing}"

    return re.sub(
        r"\b(biz_customers|biz_invoices)\b(\s+(?:as\s+)?([a-z_][a-z0-9_]*))?",
        _replace,
        sql,
        flags=re.IGNORECASE,
    )


def execute_readonly_sql(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user: User,
    raw_sql: str,
) -> dict[str, object]:
    """Validate and execute read-only SQL, logging ToolRun and AuditEvent."""
    start = time.perf_counter()
    seed_business_sample_data(db, workspace_id)
    validated_sql = validate_readonly_sql(raw_sql)
    scoped_sql = _scope_sql_to_workspace(validated_sql)

    if db.get_bind() is not None and db.get_bind().dialect.name == "postgresql":
        db.execute(text("SET LOCAL statement_timeout = 3000"))

    stmt = text(scoped_sql).bindparams(bindparam("ws_id", value=workspace_id, type_=Uuid(as_uuid=True)))
    result = db.execute(stmt)
    columns = list(result.keys())
    rows = [dict(zip(columns, row, strict=True)) for row in result.fetchall()]

    duration_ms = int((time.perf_counter() - start) * 1000)
    tool_run = ToolRun(
        workspace_id=workspace_id,
        user_id=user.id,
        tool_name="sql_assistant_execute",
        status="completed",
        input_payload={"sql": validated_sql},
        output_payload={"row_count": len(rows), "columns": columns},
        duration_ms=duration_ms,
    )
    db.add(tool_run)
    record_audit_event(
        db,
        event_type="sql_executed",
        resource_type="tool_run",
        resource_id=str(tool_run.id),
        actor_user_id=user.id,
        workspace_id=workspace_id,
        metadata={"row_count": len(rows)},
    )
    db.commit()

    return {
        "validated_sql": validated_sql,
        "columns": columns,
        "rows": rows,
        "row_count": len(rows),
        "duration_ms": duration_ms,
    }
