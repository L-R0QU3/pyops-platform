"""seed roles

Revision ID: a1b2c3d4e5f6
Revises: ed53f8674878
"""

from alembic import op

revision = "a1b2c3d4e5f6"
down_revision = "ed53f8674878"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Idempotente: si el rol ya existe no se duplica.
    op.execute(
        """
        INSERT INTO roles (name, description) VALUES
            ('admin', 'Administrador: gestiona usuarios y configuración'),
            ('technician', 'Técnico: administra equipos, monitores y tareas autorizadas'),
            ('viewer', 'Consulta: solo lectura')
        ON CONFLICT (name) DO NOTHING
        """
    )


def downgrade() -> None:
    # No se borran roles: pueden estar referenciados por usuarios. Desaparecen si se baja hasta la base.
    pass
