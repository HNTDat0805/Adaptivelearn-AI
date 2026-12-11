"""Split standard USER role into TEACHER and STUDENT roles while keeping ADMIN intact.

Revision ID: 0013_split_user_into_teacher_student
Revises: 0012_exam_proctoring_violations
Create Date: 2026-12-11 14:30:00.000000

"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0013_split_user_into_teacher_student"
down_revision: str | None = "0012_exam_proctoring_violations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SEED_NAMESPACE = uuid.UUID("6ba7b810-9dad-11d1-80b4-00c04fd430c8")

STUDENT_PERMISSIONS: tuple[str, ...] = (
    "profile:read",
    "profile:update",
    "course:read",
    "lesson:read",
    "assessment:read",
    "assessment:submit",
    "analytics:read",
)

TEACHER_PERMISSIONS: tuple[str, ...] = (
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
    "assessment:create",
    "assessment:update",
    "assessment:grade",
    "student:read",
    "analytics:read",
    "analytics:export",
)


def generate_seed_uuid(category: str, name: str) -> uuid.UUID:
    """Generate deterministic UUIDv5 matching RBAC baseline migrations."""
    return uuid.uuid5(SEED_NAMESPACE, f"adaptivelearn:{category}:{name}")


def _ensure_role_with_permissions(
    conn: sa.Connection,
    *,
    role_name: str,
    description: str,
    perm_names: tuple[str, ...],
    now: datetime,
) -> uuid.UUID:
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

    role_id = conn.scalar(
        sa.select(roles_table.c.id).where(roles_table.c.name == role_name)
    )
    if role_id is None:
        role_id = generate_seed_uuid("role", role_name)
        conn.execute(
            roles_table.insert().values(
                id=role_id,
                name=role_name,
                description=description,
                created_at=now,
                updated_at=now,
            )
        )

    existing_perms = {
        row[1]: row[0]
        for row in conn.execute(
            sa.select(permissions_table.c.id, permissions_table.c.name).where(
                permissions_table.c.name.in_(perm_names)
            )
        ).all()
    }
    for perm_name in perm_names:
        if perm_name not in existing_perms:
            new_pid = generate_seed_uuid("permission", perm_name)
            conn.execute(
                permissions_table.insert().values(
                    id=new_pid,
                    name=perm_name,
                    description=f"Permission for {perm_name}",
                    created_at=now,
                    updated_at=now,
                )
            )
            existing_perms[perm_name] = new_pid

    linked_perm_ids = set(
        conn.scalars(
            sa.select(role_permissions_table.c.permission_id).where(
                role_permissions_table.c.role_id == role_id
            )
        ).all()
    )
    missing_links = [
        {"role_id": role_id, "permission_id": existing_perms[p]}
        for p in perm_names
        if existing_perms[p] not in linked_perm_ids
    ]
    if missing_links:
        conn.execute(role_permissions_table.insert(), missing_links)

    return role_id


def upgrade() -> None:
    """Create STUDENT and TEACHER roles and migrate non-admin USER accounts."""
    conn = op.get_bind()
    now = datetime.now(UTC)

    student_role_id = _ensure_role_with_permissions(
        conn,
        role_name="STUDENT",
        description="Student role for course learning and assessment taking",
        perm_names=STUDENT_PERMISSIONS,
        now=now,
    )
    teacher_role_id = _ensure_role_with_permissions(
        conn,
        role_name="TEACHER",
        description=(
            "Instructor role for course, class, assessment, and proctoring management"
        ),
        perm_names=TEACHER_PERMISSIONS,
        now=now,
    )

    roles_table = sa.table(
        "roles",
        sa.column("id", sa.Uuid(as_uuid=True)),
        sa.column("name", sa.String),
    )
    user_roles_table = sa.table(
        "user_roles",
        sa.column("user_id", sa.Uuid(as_uuid=True)),
        sa.column("role_id", sa.Uuid(as_uuid=True)),
    )
    users_table = sa.table(
        "users",
        sa.column("id", sa.Uuid(as_uuid=True)),
        sa.column("email", sa.String),
    )

    legacy_user_role_id = conn.scalar(
        sa.select(roles_table.c.id).where(roles_table.c.name == "USER")
    )
    if legacy_user_role_id is None:
        return

    legacy_user_ids = list(
        conn.scalars(
            sa.select(user_roles_table.c.user_id).where(
                user_roles_table.c.role_id == legacy_user_role_id
            )
        ).all()
    )
    if not legacy_user_ids:
        return

    educator_ids: set[uuid.UUID] = set()
    educator_ids.update(
        conn.scalars(
            sa.select(users_table.c.id).where(
                users_table.c.email.in_(
                    ("user1@adaptivelearn.ai", "user@adaptivelearn.ai")
                )
            )
        ).all()
    )

    insp = sa.inspect(conn)
    educator_sources: tuple[tuple[str, str], ...] = (
        ("courses", "creator_id"),
        ("classes", "teacher_id"),
        ("assessments", "creator_id"),
        ("questions", "creator_id"),
        ("classroom_sessions", "host_id"),
    )
    for table_name, col_name in educator_sources:
        if insp.has_table(table_name):
            tbl = sa.table(table_name, sa.column(col_name, sa.Uuid(as_uuid=True)))
            educator_ids.update(
                uid
                for uid in conn.scalars(
                    sa.select(tbl.c[col_name]).where(tbl.c[col_name].is_not(None))
                ).all()
                if uid is not None
            )

    forced_student_ids = set(
        conn.scalars(
            sa.select(users_table.c.id).where(
                users_table.c.email.in_(("user2@adaptivelearn.ai",))
            )
        ).all()
    )
    educator_ids.difference_update(forced_student_ids)

    existing_assignments: set[tuple[uuid.UUID, uuid.UUID]] = {
        (row[0], row[1])
        for row in conn.execute(
            sa.select(user_roles_table.c.user_id, user_roles_table.c.role_id).where(
                user_roles_table.c.role_id.in_((student_role_id, teacher_role_id))
            )
        ).all()
    }

    inserts: list[dict[str, uuid.UUID]] = []
    for uid in legacy_user_ids:
        target_rid = teacher_role_id if uid in educator_ids else student_role_id
        if (uid, target_rid) not in existing_assignments:
            inserts.append({"user_id": uid, "role_id": target_rid})
            existing_assignments.add((uid, target_rid))

    if inserts:
        conn.execute(user_roles_table.insert(), inserts)

    conn.execute(
        user_roles_table.delete().where(
            user_roles_table.c.role_id == legacy_user_role_id
        )
    )


def downgrade() -> None:
    """Restore STUDENT and TEACHER role assignments back to USER."""
    conn = op.get_bind()
    now = datetime.now(UTC)

    user_role_id = _ensure_role_with_permissions(
        conn,
        role_name="USER",
        description="Standard platform user compatibility role",
        perm_names=TEACHER_PERMISSIONS + ("assessment:submit",),
        now=now,
    )

    roles_table = sa.table(
        "roles",
        sa.column("id", sa.Uuid(as_uuid=True)),
        sa.column("name", sa.String),
    )
    user_roles_table = sa.table(
        "user_roles",
        sa.column("user_id", sa.Uuid(as_uuid=True)),
        sa.column("role_id", sa.Uuid(as_uuid=True)),
    )

    split_role_ids = list(
        conn.scalars(
            sa.select(roles_table.c.id).where(
                roles_table.c.name.in_(("STUDENT", "TEACHER"))
            )
        ).all()
    )
    if not split_role_ids:
        return

    affected_user_ids = set(
        conn.scalars(
            sa.select(user_roles_table.c.user_id).where(
                user_roles_table.c.role_id.in_(split_role_ids)
            )
        ).all()
    )
    existing_user_holders = set(
        conn.scalars(
            sa.select(user_roles_table.c.user_id).where(
                user_roles_table.c.role_id == user_role_id
            )
        ).all()
    )
    inserts = [
        {"user_id": uid, "role_id": user_role_id}
        for uid in affected_user_ids
        if uid not in existing_user_holders
    ]
    if inserts:
        conn.execute(user_roles_table.insert(), inserts)

    conn.execute(
        user_roles_table.delete().where(user_roles_table.c.role_id.in_(split_role_ids))
    )
