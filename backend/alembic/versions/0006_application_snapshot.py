from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "applications",
        sa.Column("submission_snapshot", postgresql.JSONB(), nullable=True),
    )
    op.execute(
        """
        CREATE FUNCTION protect_application_snapshot() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.submission_snapshot IS DISTINCT FROM OLD.submission_snapshot
               OR (OLD.submission_snapshot IS NOT NULL AND
                   (NEW.team_id IS DISTINCT FROM OLD.team_id OR NEW.topic_id IS DISTINCT FROM OLD.topic_id)) THEN
                RAISE EXCEPTION 'Application submission snapshot is immutable' USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END;
        $$
    """
    )
    op.execute(
        """
        CREATE TRIGGER application_snapshot_immutable
        BEFORE UPDATE OF submission_snapshot, team_id, topic_id ON applications
        FOR EACH ROW EXECUTE FUNCTION protect_application_snapshot()
    """
    )


def downgrade():
    op.execute("DROP TRIGGER application_snapshot_immutable ON applications")
    op.execute("DROP FUNCTION protect_application_snapshot()")
    op.drop_column("applications", "submission_snapshot")
