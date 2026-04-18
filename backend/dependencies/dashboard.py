"""
Dashboard views for allotted-vs-actual tracking.

SQL-based rollups of time entries per client and per accountant.
No LLM arithmetic — all aggregations in SQL.
"""
from __future__ import annotations

from django.db import connection


def get_time_rollup_per_client(firm_id: str, tax_year: int | None = None):
    """
    Get time entry rollup per client.

    Returns total minutes spent per client in the given tax year.
    """
    # Use raw SQL for proper time delta calculation
    with connection.cursor() as cur:
        if tax_year:
            cur.execute(
                """
                SELECT 
                    c.slug as client_slug,
                    c.name_ct as client_name,
                    EXTRACT(EPOCH FROM (te.ended_at - te.started_at)) / 60 as total_minutes
                FROM dependencies_timeentry te
                JOIN dependencies_dependency d ON te.dependency_id = d.id
                JOIN clients_client c ON d.client_id = c.id
                WHERE c.firm_id = %s
                AND d.tax_year = %s
                AND te.ended_at IS NOT NULL
                GROUP BY c.slug, c.name_ct
                ORDER BY total_minutes DESC
                """,
                [firm_id, tax_year],
            )
        else:
            cur.execute(
                """
                SELECT 
                    c.slug as client_slug,
                    c.name_ct as client_name,
                    EXTRACT(EPOCH FROM (te.ended_at - te.started_at)) / 60 as total_minutes
                FROM dependencies_timeentry te
                JOIN dependencies_dependency d ON te.dependency_id = d.id
                JOIN clients_client c ON d.client_id = c.id
                WHERE c.firm_id = %s
                AND te.ended_at IS NOT NULL
                GROUP BY c.slug, c.name_ct
                ORDER BY total_minutes DESC
                """,
                [firm_id],
            )

        columns = [desc[0] for desc in cur.description]
        rows = [dict(zip(columns, row)) for row in cur.fetchall()]

    return rows


def get_time_rollup_per_accountant(firm_id: str, tax_year: int | None = None):
    """
    Get time entry rollup per accountant.

    Returns total minutes spent per accountant in the given tax year.
    """
    with connection.cursor() as cur:
        if tax_year:
            cur.execute(
                """
                SELECT 
                    u.username as accountant_name,
                    EXTRACT(EPOCH FROM (te.ended_at - te.started_at)) / 60 as total_minutes,
                    COUNT(*) as entry_count
                FROM dependencies_timeentry te
                JOIN dependencies_dependency d ON te.dependency_id = d.id
                JOIN core_user u ON te.accountant_id = u.id
                WHERE d.firm_id = %s
                AND d.tax_year = %s
                AND te.ended_at IS NOT NULL
                GROUP BY u.username
                ORDER BY total_minutes DESC
                """,
                [firm_id, tax_year],
            )
        else:
            cur.execute(
                """
                SELECT 
                    u.username as accountant_name,
                    EXTRACT(EPOCH FROM (te.ended_at - te.started_at)) / 60 as total_minutes,
                    COUNT(*) as entry_count
                FROM dependencies_timeentry te
                JOIN dependencies_dependency d ON te.dependency_id = d.id
                JOIN core_user u ON te.accountant_id = u.id
                WHERE d.firm_id = %s
                AND te.ended_at IS NOT NULL
                GROUP BY u.username
                ORDER BY total_minutes DESC
                """,
                [firm_id],
            )

        columns = [desc[0] for desc in cur.description]
        rows = [dict(zip(columns, row)) for row in cur.fetchall()]

    return rows


def get_allotted_vs_actual(firm_id: str, tax_year: int):
    """
    Get allotted vs actual time per dependency.

    For M2, allotted time is set per dependency type (configurable per firm).
    This function returns the margin delta per client and per accountant.
    """
    # For M2, we'll use a simple allotted time per dependency type
    # In production, this would be stored in a firm-level configuration
    allotted_minutes_per_kind = {
        "w2": 15,  # 15 minutes allotted for W-2
        "1099_int": 10,
        "1099_div": 10,
        "bank_statement_q4": 20,
        "default": 15,
    }

    with connection.cursor() as cur:
        cur.execute(
            """
            SELECT 
                c.slug as client_slug,
                d.kind as dependency_kind,
                COUNT(*) as count,
                EXTRACT(EPOCH FROM (SUM(te.ended_at - te.started_at))) / 60 as actual_minutes
            FROM dependencies_dependency d
            JOIN clients_client c ON d.client_id = c.id
            LEFT JOIN dependencies_timeentry te ON d.id = te.dependency_id
            WHERE c.firm_id = %s
            AND d.tax_year = %s
            AND te.ended_at IS NOT NULL
            GROUP BY c.slug, d.kind
            """,
            [firm_id, tax_year],
        )

        columns = [desc[0] for desc in cur.description]
        rows = [dict(zip(columns, row)) for row in cur.fetchall()]

    # Calculate allotted vs actual
    results = []
    for row in rows:
        kind = row["dependency_kind"]
        count = row["count"]
        actual = row["actual_minutes"] or 0
        allotted_per_item = allotted_minutes_per_kind.get(kind, allotted_minutes_per_kind["default"])
        total_allotted = allotted_per_item * count
        margin = total_allotted - actual

        results.append({
            "client_slug": row["client_slug"],
            "dependency_kind": kind,
            "count": count,
            "allotted_minutes": total_allotted,
            "actual_minutes": actual,
            "margin_minutes": margin,
            "margin_percent": (margin / total_allotted * 100) if total_allotted > 0 else 0,
        })

    return results
