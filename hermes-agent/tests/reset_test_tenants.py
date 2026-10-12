import os
import re

import psycopg
from psycopg import sql
from dotenv import load_dotenv

load_dotenv()

admin_url = os.environ["ADMIN_DATABASE_URL"]

with psycopg.connect(admin_url, autocommit=True) as conn:
    with conn.cursor() as cur:
        cur.execute("""
            SELECT rolname
            FROM pg_roles
            WHERE rolname ~ '^hermes_user_[0-9]+$'
            ORDER BY rolname
        """)

        roles = [row[0] for row in cur.fetchall()]

        for role in roles:
            user_id = role.removeprefix("hermes_user_")
            schema = f"hermes_user_{user_id}_access"

            print(f"Removing {role} and {schema}")

            cur.execute(
                sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(
                    sql.Identifier(schema)
                )
            )

            cur.execute(
                sql.SQL("DROP OWNED BY {}").format(
                    sql.Identifier(role)
                )
            )

            cur.execute(
                sql.SQL("DROP ROLE IF EXISTS {}").format(
                    sql.Identifier(role)
                )
            )

            cur.execute(
                """
                DELETE FROM public.hermes_user_config
                WHERE user_id = %s
                """,
                (int(user_id),),
            )

            print(f"Deleted tenant {user_id}")

print("Test tenant cleanup completed.")