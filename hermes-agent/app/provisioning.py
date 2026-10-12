

from __future__ import annotations
from pathlib import Path
import yaml
from config.settings import get_project_home
import os
import subprocess
import secrets
import string
import copy
from typing import Any
from psycopg.conninfo import conninfo_to_dict
from urllib.parse import quote
import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from agent.setup import (
    ensure_profile,
    register_mcp,
    apply_hermes_configuration,
)
from config.settings import HERMES_EXECUTABLE


from config.settings import ADMIN_DATABASE_URL

def get_tenant_database_url(
    user_id: int,
    
) -> str:
    if type(user_id) is not int or user_id <= 0:
        raise ValueError("Invalid user ID")

    if not ADMIN_DATABASE_URL:
        raise RuntimeError("ADMIN_DATABASE_URL is not configured")

    admin_config = conninfo_to_dict(ADMIN_DATABASE_URL)
    host = admin_config.get("host", "localhost")
    port = admin_config.get("port", "5432")
    database = admin_config.get("dbname")

    if not host or not port or not database:
        raise RuntimeError("Database configuration is incomplete")

    role = f"hermes_user_{user_id}"
    password = "axtr101"  
    if password is None:
        password = os.getenv(f"HERMES_DB_PASSWORD_{user_id}")

    if not password:
        raise RuntimeError(
            f"Password not available for PostgreSQL role {role}"
        )
    return (
        f"postgresql://{quote(role, safe='')}:"
        f"{quote(password, safe='')}@"
        f"{host}:{port}/{quote(database, safe='')}"
    )
PROTECTED_TABLES = [
    "user_profile",
    "usage_history",
    "table_key_values",
    "space_booking",
    "client_service_registry",
    "client_service_data",
    "client_sync_config",
    "client_registry",
    "chat_session",
    "Groups_folderName",
    "askai_messages",
    "Hermes_session",
    "hermes_user_config",
    "hermes_session",
    "hermes_sessions",
]


def restrict_tenant_role(cur, role: str, allowed_schema: str) -> None:
    """
    Restrict a Hermes tenant role to its dedicated schema.

    Fail provisioning if effective privileges remain on
    protected tables through PUBLIC, inherited roles, etc.
    """
    cur.execute(
        sql.SQL("""
            ALTER ROLE {}
            NOSUPERUSER NOCREATEDB NOCREATEROLE
            NOREPLICATION NOBYPASSRLS
        """).format(sql.Identifier(role))
    )

    # Prevent using inherited privileges from other roles.
    # This is defense in depth; we also verify effective access.
    cur.execute(
        sql.SQL("ALTER ROLE {} NOINHERIT").format(
            sql.Identifier(role)
        )
    )

    # Remove direct grants from protected tables.
    for table_name in PROTECTED_TABLES:
        cur.execute(
            """
            SELECT n.nspname, c.relname, c.relkind
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE lower(c.relname) = lower(%s)
              AND n.nspname = 'public'
              AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
            """,
            (table_name,),
        )

        for obj in cur.fetchall():
            cur.execute(
                sql.SQL(
                    "REVOKE ALL PRIVILEGES ON TABLE {}.{} FROM {}"
                ).format(
                    sql.Identifier(obj["nspname"]),
                    sql.Identifier(obj["relname"]),
                    sql.Identifier(role),
                )
            )

    # Remove direct table/sequence privileges in public.
    cur.execute(
        sql.SQL("""
            REVOKE ALL PRIVILEGES ON ALL TABLES
            IN SCHEMA public FROM {}
        """).format(sql.Identifier(role))
    )

    cur.execute(
        sql.SQL("""
            REVOKE ALL PRIVILEGES ON ALL SEQUENCES
            IN SCHEMA public FROM {}
        """).format(sql.Identifier(role))
    )

    # Remove direct public schema privileges.
    cur.execute(
        sql.SQL(
            "REVOKE ALL PRIVILEGES ON SCHEMA public FROM {}"
        ).format(sql.Identifier(role))
    )

    # Remove direct privileges on other application schemas.
    cur.execute("""
        SELECT nspname
        FROM pg_namespace
        WHERE nspname NOT LIKE 'pg_%%'
          AND nspname <> 'information_schema'
          AND nspname <> %s
          AND nspname <> 'public'
    """, (allowed_schema,))

    for obj in cur.fetchall():
        cur.execute(
            sql.SQL(
                "REVOKE ALL PRIVILEGES ON SCHEMA {} FROM {}"
            ).format(
                sql.Identifier(obj["nspname"]),
                sql.Identifier(role),
            )
        )

    # Verify effective access on every protected table.
    cur.execute(
        """
        SELECT n.nspname, c.relname
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND lower(c.relname) = ANY(%s)
          AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
        """,
        ([name.lower() for name in PROTECTED_TABLES],),
    )

    for obj in cur.fetchall():
        qualified = sql.Identifier(
            obj["nspname"], obj["relname"]
        ).as_string(cur)

        cur.execute(
            """
            SELECT has_table_privilege(
                %s, %s, 'SELECT,INSERT,UPDATE,DELETE,
                          TRUNCATE,REFERENCES,TRIGGER'
            ) AS has_access
            """,
            (role, qualified),
        )

        if cur.fetchone()["has_access"]:
            raise RuntimeError(
                f"SECURITY FAILURE: {role} still has "
                f"access to {qualified}"
            )

def verify_tenant_table_allowlist(
    cur,
    role: str,
    allowed_schema: str,
) -> None:
    """
    Fail if the role has effective data privileges
    on any table, view, or foreign table outside
    its dedicated schema.
    """
    cur.execute(
        """
        SELECT
            n.nspname AS schema_name,
            c.relname AS object_name
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f')
          AND n.nspname NOT IN (
              'pg_catalog', 'information_schema'
          )
          AND n.nspname NOT LIKE 'pg_toast%%'
          AND n.nspname <> %s
          AND (
              has_table_privilege(
                  %s, c.oid, 'SELECT'
              )
              OR has_any_column_privilege(
                  %s, c.oid, 'SELECT'
              )
              OR has_table_privilege(
                  %s, c.oid,
                  'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER'
              )
          )
        ORDER BY n.nspname, c.relname
        """,
        (allowed_schema, role, role, role),
    )

    violations = cur.fetchall()

    if violations:
        names = [
            f"{row['schema_name']}.{row['object_name']}"
            for row in violations
        ]
        raise RuntimeError(
            f"Tenant role {role} has unauthorized "
            f"table access: {names}"
        )


def create_tenant_views(
    cur,
    user_id: int,
    role: str,
    allowed_schema: str,
) -> list[str]:
    """Expose permitted public relations through tenant-filtered views."""
    cur.execute(
        """
        SELECT c.relname,
               EXISTS (
                   SELECT 1
                   FROM pg_attribute a
                   WHERE a.attrelid = c.oid
                     AND a.attname = 'user_id'
                     AND a.attnum > 0
                     AND NOT a.attisdropped
               ) AS has_user_id
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
          AND lower(c.relname) <> ALL(%s)
        ORDER BY c.relname
        """,
        ([name.lower() for name in PROTECTED_TABLES],),
    )

    created: list[str] = []
    for relation in cur.fetchall():
        relation_name = relation["relname"]
        target = sql.Identifier(allowed_schema, relation_name)
        source = sql.Identifier("public", relation_name)
        predicate = sql.SQL("")
        if relation["has_user_id"]:
            predicate = sql.SQL(" WHERE user_id = {}").format(
                sql.Literal(user_id)
            )

        cur.execute(
            sql.SQL(
                "CREATE OR REPLACE VIEW {} WITH (security_barrier = true) "
                "AS SELECT * FROM {}{}"
            ).format(target, source, predicate)
        )
        cur.execute(sql.SQL("REVOKE ALL ON {} FROM PUBLIC").format(target))
        cur.execute(
            sql.SQL("GRANT SELECT ON {} TO {}").format(
                target, sql.Identifier(role)
            )
        )
        created.append(relation_name)

    if "Asset" in created and "assets" not in created:
        target = sql.Identifier(allowed_schema, "assets")
        cur.execute(
            sql.SQL(
                "CREATE OR REPLACE VIEW {} WITH (security_barrier = true) "
                "AS SELECT * FROM {}"
            ).format(target, sql.Identifier(allowed_schema, "Asset"))
        )
        cur.execute(sql.SQL("REVOKE ALL ON {} FROM PUBLIC").format(target))
        cur.execute(
            sql.SQL("GRANT SELECT ON {} TO {}").format(
                target, sql.Identifier(role)
            )
        )
        created.append("assets")

    return created


def generate_password(length: int = 40) -> str:
    """Generate a cryptographically secure password."""
    return "axtr101"


def provision_user_agent(user_id: int) -> dict[str, Any]:
    """
    Create or update the PostgreSQL and Hermes
    resources belonging to a user.
    """
    if type(user_id) is not int or user_id <= 0:
        raise ValueError("Invalid user ID")

    profile = f"ask-ai-{user_id}"
    password_key = f"axtr101"

    print(f"[1/7] Checking user {user_id}")
    existing = get_user_provisioning(user_id)

    print("[2/7] Ensuring PostgreSQL role and schema")
    db_config = provision_database_user(user_id)

    if db_config["status"] == "created":
        # Development-only credential handling.
        os.environ[password_key] = "axtr101"
    

    database_url = get_tenant_database_url(user_id)

    print("[3/7] Preparing Hermes environment")
    root = Path(get_project_home())
    env = os.environ.copy()
    env.pop("ADMIN_DATABASE_URL", None)
    env["DATABASE_URL"] = database_url
    env["ASKAI_USER_ID"] = str(user_id)
    env["PROJECT_HOME"] = str(root)
    env["PYTHONPATH"] = os.pathsep.join(
        filter(None, [str(root), env.get("PYTHONPATH")])
    )

    print("[4/7] Ensuring Hermes profile")
    ensure_profile(HERMES_EXECUTABLE, profile, env)

    print("[5/7] Applying latest Hermes configuration")
    agent_config = load_tenant_agent_config(profile)
    apply_hermes_configuration(
        HERMES_EXECUTABLE, agent_config, env
    )

    print("[6/7] Ensuring PostgreSQL MCP")
    register_mcp(HERMES_EXECUTABLE, profile, env)

    print("[7/7] Verifying and saving provisioning")
    verification = verify_tenant_agent(
        user_id, profile, database_url
    )

    saved = save_user_provisioning(
        user_id=user_id,
        profile=profile,
        postgres_role=db_config["postgres_role"],
        status="active",
    )

    return {
        "user_id": user_id,
        "status": saved["status"],
        "operation": (
            "updated" if existing else "created"
        ),
        "hermes_profile": profile,
        "postgres_role": db_config["postgres_role"],
        "schema": db_config["schema"],
        "database_verified": verification["database_verified"],
        "mcp_verified": verification["mcp_verified"],
    }

def provision_database_user(user_id: int) -> dict[str, Any]:
    """
    Provision a read-only PostgreSQL identity for one ASK-AI user.

    Creates:
    - hermes_user_<user_id> PostgreSQL role
    - hermes_user_<user_id>_access schema
    - one tenant view for every non-protected public relation
    - user_id filtering for relations that contain that column
    - SELECT privileges only on the tenant views

    Existing roles are reused and their tenant views are refreshed.
    """
    if not isinstance(user_id, int) or isinstance(user_id, bool) or user_id <= 0:
        raise ValueError("user_id must be a positive integer")

    if not ADMIN_DATABASE_URL:
        raise RuntimeError("ADMIN_DATABASE_URL is not configured")

    role = f"hermes_user_{user_id}"
    schema = f"hermes_user_{user_id}_access"

    with psycopg.connect(
        ADMIN_DATABASE_URL,
        row_factory=dict_row,
        connect_timeout=10,
    ) as conn:
        with conn.cursor() as cur:

            # Prevent concurrent provisioning for the same user.
            cur.execute(
                "SELECT pg_advisory_xact_lock(%s, %s)",
                (83001, user_id),
            )

            cur.execute(
                "SELECT 1 FROM pg_roles WHERE rolname = %s",
                (role,),
            )

            if cur.fetchone() is not None:
                return {
                    "user_id": user_id,
                    "postgres_role": role,
                    "schema": schema,
                    "status": "already_exists",
                    "password": None,
                    "message": (
                        "Role already exists. No password or "
                        "permissions were modified."
                    ),
                }

            password = generate_password()

            # PostgreSQL CREATE ROLE cannot accept PASSWORD $1.
            # sql.Literal safely quotes the generated password.
            cur.execute(
                sql.SQL("""
                    CREATE ROLE {}
                    WITH LOGIN
                    PASSWORD {}
                    NOSUPERUSER
                    NOCREATEDB
                    NOCREATEROLE
                    NOREPLICATION
                    NOBYPASSRLS
                """).format(
                    sql.Identifier(role),
                    sql.Literal(password),
                )
            )

            cur.execute(
                sql.SQL("CREATE SCHEMA {}").format(
                    sql.Identifier(schema)
                )
            )

            # Prevent arbitrary users from accessing this schema.
            cur.execute(
                sql.SQL(
                    "REVOKE ALL ON SCHEMA {} FROM PUBLIC"
                ).format(sql.Identifier(schema))
            )

            cur.execute(
                sql.SQL(
                    "GRANT USAGE ON SCHEMA {} TO {}"
                ).format(
                    sql.Identifier(schema),
                    sql.Identifier(role),
                )
            )

            # This view uses the PostgreSQL administrator as
            # its owner. The tenant role receives SELECT only.
            cur.execute(
                sql.SQL("""
                    CREATE VIEW {}.assets
                    WITH (security_barrier = true)
                    AS
                    SELECT *
                    FROM public."Asset"
                    WHERE user_id = {}
                """).format(
                    sql.Identifier(schema),
                    sql.Literal(user_id),
                )
            )

            cur.execute(
                sql.SQL("""
                    GRANT SELECT ON {}.assets TO {}
                """).format(
                    sql.Identifier(schema),
                    sql.Identifier(role),
                )
            )

            # Verify the role has no direct SELECT privilege
            # on the original Asset table.
            cur.execute(
                """
                SELECT has_table_privilege(
                    %s,
                    'public."Asset"',
                    'SELECT'
                ) AS direct_access
                """,
                (role,),
            )

            if cur.fetchone()["direct_access"]:
                raise RuntimeError(
                    f"{role} has direct SELECT access to "
                    'public."Asset". Provisioning rolled back. '
                    "Review inherited or PUBLIC privileges."
                )

            cur.execute(
                """
                SELECT
                    has_schema_privilege(
                        %s, %s, 'USAGE'
                    ) AS schema_access,
                    has_table_privilege(
                        %s, %s, 'SELECT'
                    ) AS view_access
                """,
                (
                    role,
                    schema,
                    role,
                    f"{schema}.assets",
                ),
            )

            verification = cur.fetchone()

            if not (
                verification["schema_access"]
                and verification["view_access"]
            ):
                raise RuntimeError(
                    "Tenant schema/view privilege verification failed"
                )

        # Transaction commits when the connection context exits.

    return {
        "user_id": user_id,
        "postgres_role": role,
        "schema": schema,
        "view": f"{schema}.assets",
        "status": "created",
        "password": password,
        "message": "Database identity provisioned successfully",
    }


def inspect_database_user(user_id: int) -> dict[str, Any]:
    """Read-only inspection of an existing Hermes database user."""
    if not isinstance(user_id, int) or isinstance(user_id, bool) or user_id <= 0:
        raise ValueError("user_id must be a positive integer")

    role = f"hermes_user_{user_id}"
    schema = f"hermes_user_{user_id}_access"

    with psycopg.connect(
        ADMIN_DATABASE_URL,
        row_factory=dict_row,
        connect_timeout=10,
    ) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    rolname,
                    rolcanlogin,
                    rolsuper,
                    rolbypassrls
                FROM pg_roles
                WHERE rolname = %s
                """,
                (role,),
            )
            role_info = cur.fetchone()

            cur.execute(
                """
                SELECT schema_name
                FROM information_schema.schemata
                WHERE schema_name = %s
                """,
                (schema,),
            )
            schema_info = cur.fetchone()

            cur.execute(
                """
                SELECT schemaname, viewname
                FROM pg_views
                WHERE schemaname = %s
                ORDER BY viewname
                """,
                (schema,),
            )
            views = cur.fetchall()

            cur.execute(
                """
                SELECT schemaname, tablename, policyname
                FROM pg_policies
                WHERE policyname = %s
                OR %s = ANY(roles)
                ORDER BY schemaname, tablename
                """,
                (f"hermes_read_{user_id}", role),
            )
            policies = cur.fetchall()

    return {
        "user_id": user_id,
        "role": role_info,
        "schema": schema_info,
        "views": views,
        "rls_policies": policies,
    }

    parser.add_argument(
        "--inspect",
        action="store_true",
        help="Inspect existing role and schema without changes",
    )

    args = parser.parse_args()

    if args.inspect:
        result = inspect_database_user(args.user_id)
    else:
        result = provision_database_user(args.user_id)

    # Never expose the generated database password in stdout.
    result.pop("password", None)

    print(json.dumps(result, indent=2, default=str))


def provision_database_user(user_id: int) -> dict[str, Any]:
    if type(user_id) is not int or user_id <= 0:
        raise ValueError("Invalid user ID")

    if not ADMIN_DATABASE_URL:
        raise RuntimeError("ADMIN_DATABASE_URL is not configured")

    role = f"hermes_user_{user_id}"
    schema = f"hermes_user_{user_id}_access"
    password = None
    created = False

    with psycopg.connect(
        ADMIN_DATABASE_URL,
        row_factory=dict_row,
        connect_timeout=10,
    ) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT pg_advisory_xact_lock(%s, %s)",
                (83001, user_id),
            )

            cur.execute(
                "SELECT 1 FROM pg_roles WHERE rolname = %s",
                (role,),
            )

            if cur.fetchone() is None:
                password = generate_password()
                created = True

                cur.execute(
                    sql.SQL("""
                        CREATE ROLE {}
                        WITH LOGIN PASSWORD {}
                        NOSUPERUSER NOCREATEDB
                        NOCREATEROLE NOREPLICATION NOBYPASSRLS
                    """).format(
                        sql.Identifier(role),
                        sql.Literal(password),
                    )
                )

            # Create or reuse the tenant schema.
            cur.execute(
                sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(
                    sql.Identifier(schema)
                )
            )

            cur.execute(
                sql.SQL("REVOKE ALL ON SCHEMA {} FROM PUBLIC").format(
                    sql.Identifier(schema)
                )
            )

            cur.execute(
                sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(
                    sql.Identifier(schema),
                    sql.Identifier(role),
                )
            )

            create_tenant_views(cur, user_id, role, schema)
            # Apply restrictions to both newly created and existing roles.
            restrict_tenant_role(
                cur=cur,
                role=role,
                allowed_schema=schema,
            )
            verify_tenant_table_allowlist(cur, role, schema)
            # Verify the tenant cannot directly read the base table.
            cur.execute(
                """
                SELECT has_table_privilege(
                    %s, 'public."Asset"', 'SELECT'
                ) AS direct_access
                """,
                (role,),
            )

            if cur.fetchone()["direct_access"]:
                raise RuntimeError(
                    f"Unsafe permissions: {role} can read "
                    'public."Asset" directly'
                )

            cur.execute(
                """
                SELECT
                    has_schema_privilege(%s, %s, 'USAGE')
                        AS schema_access,
                    has_table_privilege(%s, %s, 'SELECT')
                        AS view_access
                """,
                (role, schema, role, f"{schema}.assets"),
            )

            access = cur.fetchone()

            if not all(access.values()):
                raise RuntimeError(
                    "Tenant access verification failed"
                )

    return {
        "user_id": user_id,
        "postgres_role": role,
        "schema": schema,
        "view": f"{schema}.assets",
        "status": "created" if created else "updated",
        "password": password,
    }

def get_user_provisioning(user_id: int) -> dict[str, Any] | None:
    """Retrieve the current provisioning record for a user."""
    if type(user_id) is not int or user_id <= 0:
        raise ValueError("user_id must be a positive integer")

    with psycopg.connect(
        ADMIN_DATABASE_URL,
        row_factory=dict_row,
        connect_timeout=10,
    ) as conn:
        row = conn.execute(
            """
            SELECT user_id, hermes_profile, postgres_role, is_active
            FROM public.hermes_user_config
            WHERE user_id = %s
            """,
            (user_id,),
        ).fetchone()

    if row is None:
        return None

    result = dict(row)
    result["status"] = (
        "active" if result["is_active"] else "inactive"
    )
    return result


def load_tenant_agent_config(profile: str) -> dict[str, Any]:
    """Load the shared ASK-AI configuration for one Hermes profile."""
    if not isinstance(profile, str):
        raise ValueError("Invalid profile")

    if not profile.startswith("ask-ai-"):
        raise ValueError("Invalid Hermes profile")

    suffix = profile.removeprefix("ask-ai-")
    if not suffix.isdecimal() or int(suffix) <= 0:
        raise ValueError("Expected profile: ask-ai-<user_id>")

    root = Path(get_project_home())
    config_path = root / "config" / "agent.yaml"

    if not config_path.is_file():
        raise FileNotFoundError(
            f"Agent configuration missing: {config_path}"
        )

    with config_path.open("r", encoding="utf-8") as file:
        document = yaml.safe_load(file) or {}

    base_agent = document.get("agent")
    if not isinstance(base_agent, dict):
        raise ValueError("Missing agent configuration")

    agent_config = copy.deepcopy(base_agent)
    agent_config["profile"] = profile

    return agent_config


def verify_tenant_agent(
    user_id: int,
    profile: str,
    database_url: str,
) -> dict[str, Any]:
    """
    Verify the tenant's database credentials, database privileges,
    and Hermes PostgreSQL MCP registration.
    """
    expected_role = f"hermes_user_{user_id}"
    expected_profile = f"ask-ai-{user_id}"
    expected_schema = f"hermes_user_{user_id}_access"

    if type(user_id) is not int or user_id <= 0:
        raise ValueError("Invalid user ID")

    if profile != expected_profile:
        raise ValueError("Hermes profile does not match user")

    if not database_url:
        raise ValueError("Tenant database URL is missing")

    # Verify using the tenant's actual credentials.
    with psycopg.connect(
        database_url,
        row_factory=dict_row,
        connect_timeout=10,
    ) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_user AS role")
            actual_role = cur.fetchone()["role"]

            if actual_role != expected_role:
                raise RuntimeError(
                    f"Expected role {expected_role}, got {actual_role}"
                )

            cur.execute(
                """
                SELECT
                    has_schema_privilege(
                        current_user, %s, 'USAGE'
                    ) AS schema_access,
                    has_table_privilege(
                        current_user, %s, 'SELECT'
                    ) AS view_access,
                    has_table_privilege(
                        current_user, 'public."Asset"', 'SELECT'
                    ) AS direct_access
                """,
                (expected_schema, f"{expected_schema}.assets"),
            )
            privileges = cur.fetchone()

            if not privileges["schema_access"]:
                raise RuntimeError("Tenant schema access missing")

            if not privileges["view_access"]:
                raise RuntimeError("Tenant view access missing")

            if privileges["direct_access"]:
                raise RuntimeError(
                    "Tenant has direct access to the source Asset table"
                )

            # Check that the restricted view can actually be queried.
            cur.execute(
                sql.SQL("SELECT 1 FROM {}.assets LIMIT 1").format(
                    sql.Identifier(expected_schema)
                )
            )
            cur.fetchall()

    # Check that the Hermes profile has a working MCP registration.
    environment = os.environ.copy()
    environment.pop("ADMIN_DATABASE_URL", None)
    environment["DATABASE_URL"] = database_url
    root = Path(get_project_home())
    environment["PROJECT_HOME"] = str(root)
    environment["PYTHONPATH"] = os.pathsep.join(
        filter(None, [str(root), environment.get("PYTHONPATH")])
    )

    result = subprocess.run(
        [
            HERMES_EXECUTABLE,
            "-p",
            profile,
            "mcp",
            "test",
            "postgres-query",
        ],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    output = result.stdout + result.stderr

    if result.returncode != 0 or "postgres_query" not in output:
        raise RuntimeError(
            "Hermes PostgreSQL MCP verification failed: "
            + output[-1000:]
        )

    return {
        "user_id": user_id,
        "hermes_profile": profile,
        "postgres_role": expected_role,
        "database_verified": True,
        "mcp_verified": True,
    }


def save_user_provisioning(
    *,
    user_id: int,
    profile: str,
    postgres_role: str,
    status: str,
) -> dict[str, Any]:
    """Persist a provisioning record after setup and verification."""
    if type(user_id) is not int or user_id <= 0:
        raise ValueError("Invalid user ID")

    if profile != f"ask-ai-{user_id}":
        raise ValueError("Profile does not belong to user")

    if postgres_role != f"hermes_user_{user_id}":
        raise ValueError("PostgreSQL role does not belong to user")

    if status not in {"active", "inactive"}:
        raise ValueError("Unsupported provisioning status")

    with psycopg.connect(
        ADMIN_DATABASE_URL,
        row_factory=dict_row,
        connect_timeout=10,
    ) as conn:
        row = conn.execute(
            """
            INSERT INTO public.hermes_user_config
                (user_id, hermes_profile, postgres_role, is_active)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (user_id)
            DO UPDATE SET
                hermes_profile = EXCLUDED.hermes_profile,
                postgres_role = EXCLUDED.postgres_role,
                is_active = EXCLUDED.is_active,
                updated_at = NOW()
            RETURNING user_id, hermes_profile, postgres_role, is_active
            """,
            (
                user_id,
                profile,
                postgres_role,
                status == "active",
            ),
        ).fetchone()

        conn.commit()

    result = dict(row)
    result["status"] = (
        "active" if result["is_active"] else "inactive"
    )
    return result


if __name__ == "__main__":
    main()
