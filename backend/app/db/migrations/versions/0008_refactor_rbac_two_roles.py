"""Refactor RBAC to strictly two system roles: ADMIN and USER.

Revision ID: 0008_refactor_rbac_two_roles
Revises: 0007_teacher_intelligence
Create Date: 2026-04-06 00:00:00.000000

"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0008_refactor_rbac_two_roles"
down_revision: str | None = "0007_teacher_intelligence"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Deterministic namespace for RBAC seed entities (matches 0002_auth_rbac_schema)
SEED_NAMESPACE = uuid.UUID("6ba7b810-9dad-11d1-80b4-00c04fd430c8")


def generate_seed_uuid(category: str, name: str) -> uuid.UUID:
    """Generate a deterministic UUID5 for baseline RBAC seed records."""
    return uuid.uuid5(SEED_NAMESPACE, f"adaptivelearn:{category}:{name}")


USER_PERMISSIONS: tuple[str, ...] = (
    "profile:read",
    "profile:update",
    "course:read",
    "course:create",
    "course:update",
    "course:delete",
    "lesson:read",
    "lesson:create",
    "lesson:update",
    "lesson:delete",
    "assessment:read",
    "assessment:submit",
    "assessment:create",
    "assessment:update",
    "assessment:grade",
    "student:read",
    "analytics:read",
    "analytics:export",
)

STUDENT_PERMISSIONS: tuple[str, ...] = (
    "profile:read",
    "profile:update",
    "course:read",
    "lesson:read",
    "assessment:read",
    "assessment:submit",
)

TEACHER_PERMISSIONS: tuple[str, ...] = USER_PERMISSIONS


def upgrade() -> None:
    """Migrate RBAC roles from (STUDENT, TEACHER, ADMIN) to (USER, ADMIN)."""
    conn = op.get_bind()
    now = datetime.now(UTC)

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
    )
    role_permissions_table = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Uuid(as_uuid=True)),
        sa.column("permission_id", sa.Uuid(as_uuid=True)),
    )
    user_roles_table = sa.table(
        "user_roles",
        sa.column("user_id", sa.Uuid(as_uuid=True)),
        sa.column("role_id", sa.Uuid(as_uuid=True)),
    )

    # 1. Ensure USER role exists
    existing_user_role_id = conn.scalar(
        sa.select(roles_table.c.id).where(roles_table.c.name == "USER")
    )
    if existing_user_role_id is None:
        user_role_id = generate_seed_uuid("role", "USER")
        conn.execute(
            roles_table.insert().values(
                id=user_role_id,
                name="USER",
                description=(
                    "Standard platform user with learning and resource-scoped "
                    "authoring permissions"
                ),
                created_at=now,
                updated_at=now,
            )
        )
    else:
        user_role_id = existing_user_role_id

    # 2. Grant USER role all standard non-admin permissions (idempotent)
    perm_rows = conn.execute(
        sa.select(permissions_table.c.id, permissions_table.c.name).where(
            permissions_table.c.name.in_(USER_PERMISSIONS)
        )
    ).all()
    existing_user_perm_ids = set(
        conn.scalars(
            sa.select(role_permissions_table.c.permission_id).where(
                role_permissions_table.c.role_id == user_role_id
            )
        ).all()
    )
    new_role_perms = [
        {
            "role_id": user_role_id,
            "permission_id": perm_id,
        }
        for perm_id, _ in perm_rows
        if perm_id not in existing_user_perm_ids
    ]
    if new_role_perms:
        conn.execute(role_permissions_table.insert(), new_role_perms)

    # 3. Migrate user_roles from STUDENT and TEACHER to USER (deduplicated)
    legacy_role_ids = list(
        conn.scalars(
            sa.select(roles_table.c.id).where(
                roles_table.c.name.in_(("STUDENT", "TEACHER"))
            )
        ).all()
    )

    if legacy_role_ids:
        affected_user_ids = set(
            conn.scalars(
                sa.select(user_roles_table.c.user_id).where(
                    user_roles_table.c.role_id.in_(legacy_role_ids)
                )
            ).all()
        )
        already_assigned_user_ids = set(
            conn.scalars(
                sa.select(user_roles_table.c.user_id).where(
                    user_roles_table.c.role_id == user_role_id
                )
            ).all()
        )
        users_to_assign = affected_user_ids - already_assigned_user_ids
        if users_to_assign:
            conn.execute(
                user_roles_table.insert(),
                [
                    {
                        "user_id": uid,
                        "role_id": user_role_id,
                    }
                    for uid in sorted(users_to_assign, key=str)
                ],
            )

        # Remove legacy user_roles and role_permissions links, then legacy roles
        conn.execute(
            user_roles_table.delete().where(
                user_roles_table.c.role_id.in_(legacy_role_ids)
            )
        )
        conn.execute(
            role_permissions_table.delete().where(
                role_permissions_table.c.role_id.in_(legacy_role_ids)
            )
        )
        conn.execute(roles_table.delete().where(roles_table.c.id.in_(legacy_role_ids)))

    # 4. Post-migration integrity verification
    remaining_legacy = conn.scalar(
        sa.select(sa.func.count())
        .select_from(roles_table)
        .where(roles_table.c.name.in_(("STUDENT", "TEACHER")))
    )
    if remaining_legacy and int(remaining_legacy) > 0:
        raise RuntimeError(
            "RBAC migration failed: legacy STUDENT/TEACHER roles still exist."
        )


def downgrade() -> None:
    """Restore legacy STUDENT and TEACHER roles from USER role assignments."""
    conn = op.get_bind()
    now = datetime.now(UTC)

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
    )
    role_permissions_table = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Uuid(as_uuid=True)),
        sa.column("permission_id", sa.Uuid(as_uuid=True)),
    )
    user_roles_table = sa.table(
        "user_roles",
        sa.column("user_id", sa.Uuid(as_uuid=True)),
        sa.column("role_id", sa.Uuid(as_uuid=True)),
    )
    courses_table = sa.table(
        "courses",
        sa.column("creator_id", sa.Uuid(as_uuid=True)),
    )
    classes_table = sa.table(
        "classes",
        sa.column("teacher_id", sa.Uuid(as_uuid=True)),
    )

    student_role_id = generate_seed_uuid("role", "STUDENT")
    teacher_role_id = generate_seed_uuid("role", "TEACHER")

    for r_id, r_name, r_desc in (
        (
            student_role_id,
            "STUDENT",
            "Learner with access to enrolled courses, lessons, and assessments",
        ),
        (
            teacher_role_id,
            "TEACHER",
            (
                "Educator capable of authoring courses, lessons, assessments, "
                "and viewing analytics"
            ),
        ),
    ):
        exists = conn.scalar(
            sa.select(roles_table.c.id).where(roles_table.c.name == r_name)
        )
        if exists is None:
            conn.execute(
                roles_table.insert().values(
                    id=r_id,
                    name=r_name,
                    description=r_desc,
                    created_at=now,
                    updated_at=now,
                )
            )

    perm_map = {
        name: pid
        for pid, name in conn.execute(
            sa.select(permissions_table.c.id, permissions_table.c.name)
        ).all()
    }
    for r_id, perm_names in (
        (student_role_id, STUDENT_PERMISSIONS),
        (teacher_role_id, TEACHER_PERMISSIONS),
    ):
        existing_pids = set(
            conn.scalars(
                sa.select(role_permissions_table.c.permission_id).where(
                    role_permissions_table.c.role_id == r_id
                )
            ).all()
        )
        rows = [
            {
                "role_id": r_id,
                "permission_id": perm_map[p_name],
            }
            for p_name in perm_names
            if p_name in perm_map and perm_map[p_name] not in existing_pids
        ]
        if rows:
            conn.execute(role_permissions_table.insert(), rows)

    user_role_id = conn.scalar(
        sa.select(roles_table.c.id).where(roles_table.c.name == "USER")
    )
    if user_role_id is not None:
        user_ids = set(
            conn.scalars(
                sa.select(user_roles_table.c.user_id).where(
                    user_roles_table.c.role_id == user_role_id
                )
            ).all()
        )
        instructor_ids = set(
            conn.scalars(sa.select(courses_table.c.creator_id)).all()
        ) | set(conn.scalars(sa.select(classes_table.c.teacher_id)).all())

        for uid in sorted(user_ids, key=str):
            target_role_id = (
                teacher_role_id if uid in instructor_ids else student_role_id
            )
            conn.execute(
                user_roles_table.insert().values(
                    user_id=uid,
                    role_id=target_role_id,
                )
            )

        conn.execute(
            user_roles_table.delete().where(user_roles_table.c.role_id == user_role_id)
        )
        conn.execute(
            role_permissions_table.delete().where(
                role_permissions_table.c.role_id == user_role_id
            )
        )
        conn.execute(roles_table.delete().where(roles_table.c.id == user_role_id))
