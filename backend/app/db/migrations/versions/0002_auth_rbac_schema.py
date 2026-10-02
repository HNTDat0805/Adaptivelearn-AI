"""Create Authentication and RBAC database schema and baseline seeds.

Revision ID: 0002_auth_rbac_schema
Revises: 0001_initial_baseline
Create Date: 2026-10-02 12:00:00.000000

"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002_auth_rbac_schema"
down_revision: str | None = "0001_initial_baseline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Deterministic namespace for seed entity UUIDs
SEED_NAMESPACE = uuid.UUID("a7b8c9d0-1234-5678-9abc-def012345678")


def generate_seed_uuid(entity_type: str, identifier: str) -> uuid.UUID:
    """Generate a deterministic UUID for system baseline seed records."""
    return uuid.uuid5(SEED_NAMESPACE, f"{entity_type}:{identifier}")


# Baseline permissions definition
BASELINE_PERMISSIONS = [
    # Profile
    ("profile:read", "View own user profile details"),
    ("profile:update", "Update own user profile details"),
    # Course management
    ("course:read", "View published course catalog and syllabus"),
    ("course:create", "Create new instructional courses"),
    ("course:update", "Modify existing course content and metadata"),
    ("course:delete", "Archive or remove courses"),
    # Lesson management
    ("lesson:read", "Access lesson instructional material"),
    ("lesson:create", "Add new lesson modules to courses"),
    ("lesson:update", "Update existing lesson content"),
    ("lesson:delete", "Delete lesson modules"),
    # Assessment management
    ("assessment:read", "View available assessments and quizzes"),
    ("assessment:submit", "Submit answers to assessments"),
    ("assessment:create", "Author new assessments and questions"),
    ("assessment:update", "Edit existing assessment parameters"),
    ("assessment:grade", "Grade student submissions and provide feedback"),
    # Analytics & Educator view
    ("student:read", "View student roster and submission details"),
    ("analytics:read", "Access learning analytics and performance telemetry"),
    ("analytics:export", "Export learning analytics datasets"),
    # Administration
    ("user:read", "View user accounts"),
    ("user:manage", "Manage user accounts, activations, and assignments"),
    ("system:admin", "Full administrative access to platform configuration"),
]

# Baseline roles definition
BASELINE_ROLES = [
    ("STUDENT", "Learner with access to enrolled courses and assessments"),
    (
        "TEACHER",
        (
            "Educator with course authoring, assessment management, "
            "and grading permissions"
        ),
    ),
    (
        "ADMIN",
        "System administrator with comprehensive platform governance capabilities",
    ),
]

# Baseline role-permission mappings
STUDENT_PERMISSIONS = [
    "profile:read",
    "profile:update",
    "course:read",
    "lesson:read",
    "assessment:read",
    "assessment:submit",
]

TEACHER_PERMISSIONS = [
    "profile:read",
    "profile:update",
    "course:read",
    "course:create",
    "course:update",
    "lesson:read",
    "lesson:create",
    "lesson:update",
    "assessment:read",
    "assessment:submit",
    "assessment:create",
    "assessment:update",
    "assessment:grade",
    "student:read",
    "analytics:read",
    "analytics:export",
]


def upgrade() -> None:
    """Create auth and RBAC tables and insert deterministic baseline seed records."""
    # 1. Create users table
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "is_verified", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    # 2. Create roles table
    op.create_table(
        "roles",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_roles_name", "roles", ["name"], unique=True)

    # 3. Create permissions table
    op.create_table(
        "permissions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_permissions_name", "permissions", ["name"], unique=True)

    # 4. Create user_roles association table
    op.create_table(
        "user_roles",
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "role_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("roles.id", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
        ),
    )

    # 5. Create role_permissions association table
    op.create_table(
        "role_permissions",
        sa.Column(
            "role_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("roles.id", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "permission_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("permissions.id", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
        ),
    )

    # Seed baseline roles, permissions, and role_permission relationships
    now = datetime.now(UTC)

    # Bind metadata table references for data insertion
    roles_table = sa.table(
        "roles",
        sa.column("id", sa.Uuid(as_uuid=True)),
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )

    permissions_table = sa.table(
        "permissions",
        sa.column("id", sa.Uuid(as_uuid=True)),
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )

    role_permissions_table = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Uuid(as_uuid=True)),
        sa.column("permission_id", sa.Uuid(as_uuid=True)),
    )

    # Insert Roles
    role_records = [
        {
            "id": generate_seed_uuid("role", role_name),
            "name": role_name,
            "description": role_desc,
            "created_at": now,
            "updated_at": now,
        }
        for role_name, role_desc in BASELINE_ROLES
    ]
    op.bulk_insert(roles_table, role_records)

    # Insert Permissions
    permission_records = [
        {
            "id": generate_seed_uuid("permission", perm_name),
            "name": perm_name,
            "description": perm_desc,
            "created_at": now,
            "updated_at": now,
        }
        for perm_name, perm_desc in BASELINE_PERMISSIONS
    ]
    op.bulk_insert(permissions_table, permission_records)

    # Map Role-Permission relationships
    role_id_map = {r[0]: generate_seed_uuid("role", r[0]) for r in BASELINE_ROLES}
    perm_id_map = {
        p[0]: generate_seed_uuid("permission", p[0]) for p in BASELINE_PERMISSIONS
    }

    rp_records: list[dict[str, uuid.UUID]] = []

    # STUDENT mappings
    for perm_name in STUDENT_PERMISSIONS:
        rp_records.append(
            {
                "role_id": role_id_map["STUDENT"],
                "permission_id": perm_id_map[perm_name],
            }
        )

    # TEACHER mappings
    for perm_name in TEACHER_PERMISSIONS:
        rp_records.append(
            {
                "role_id": role_id_map["TEACHER"],
                "permission_id": perm_id_map[perm_name],
            }
        )

    # ADMIN mappings (explicitly all baseline permissions)
    for perm_name, _ in BASELINE_PERMISSIONS:
        rp_records.append(
            {
                "role_id": role_id_map["ADMIN"],
                "permission_id": perm_id_map[perm_name],
            }
        )

    op.bulk_insert(role_permissions_table, rp_records)


def downgrade() -> None:
    """Drop auth and RBAC tables in reverse dependency order."""
    op.drop_table("role_permissions")
    op.drop_table("user_roles")
    op.drop_table("permissions")
    op.drop_table("roles")
    op.drop_table("users")
