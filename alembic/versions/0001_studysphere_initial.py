"""create StudySphere persistence tables

Revision ID: 0001_studysphere_initial
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_studysphere_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("users", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("username", sa.String(80), nullable=False), sa.Column("email", sa.String(255), nullable=False), sa.Column("password_hash", sa.String(255), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True)), sa.Column("updated_at", sa.DateTime(timezone=True)))
    op.create_index("ix_users_username", "users", ["username"], unique=True)
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    for table, columns in {
        "learning_profiles": [("id", sa.Integer(), True), ("user_id", sa.Integer(), False), ("preferred_explanation_style", sa.String(120), False), ("preferred_answer_length", sa.String(40), False), ("preferred_language", sa.String(40), False), ("learning_preferences", sa.JSON(), False), ("strengths", sa.JSON(), False), ("weaknesses", sa.JSON(), False), ("interests", sa.JSON(), False), ("updated_at", sa.DateTime(timezone=True), False)],
        "conversations": [("id", sa.Integer(), True), ("user_id", sa.Integer(), False), ("title", sa.String(200), False), ("created_at", sa.DateTime(timezone=True), False), ("updated_at", sa.DateTime(timezone=True), False)],
        "messages": [("id", sa.Integer(), True), ("conversation_id", sa.Integer(), False), ("role", sa.String(20), False), ("content", sa.Text(), False), ("sources", sa.JSON(), False), ("created_at", sa.DateTime(timezone=True), False)],
        "study_materials": [("id", sa.Integer(), True), ("user_id", sa.Integer(), False), ("filename", sa.String(255), False), ("file_type", sa.String(20), False), ("storage_path", sa.String(1000), False), ("processing_status", sa.String(30), False), ("extracted_text_reference", sa.String(1000), False), ("created_at", sa.DateTime(timezone=True), False)],
        "quizzes": [("id", sa.Integer(), True), ("user_id", sa.Integer(), False), ("material_id", sa.Integer(), False), ("title", sa.String(255), False), ("subject", sa.String(120), False), ("questions", sa.JSON(), False), ("created_at", sa.DateTime(timezone=True), False)],
        "quiz_attempts": [("id", sa.Integer(), True), ("quiz_id", sa.Integer(), False), ("user_id", sa.Integer(), False), ("answers", sa.JSON(), False), ("score", sa.Float(), False), ("feedback", sa.JSON(), False), ("completed_at", sa.DateTime(timezone=True), False)],
        "summaries": [("id", sa.Integer(), True), ("user_id", sa.Integer(), False), ("material_id", sa.Integer(), False), ("title", sa.String(255), False), ("content", sa.JSON(), False), ("created_at", sa.DateTime(timezone=True), False)],
        "study_plans": [("id", sa.Integer(), True), ("user_id", sa.Integer(), False), ("subject", sa.String(255), False), ("plan_data", sa.JSON(), False), ("start_date", sa.String(20), False), ("end_date", sa.String(20), False), ("status", sa.String(30), False), ("created_at", sa.DateTime(timezone=True), False), ("updated_at", sa.DateTime(timezone=True), False)],
        "learning_events": [("id", sa.Integer(), True), ("user_id", sa.Integer(), False), ("event_type", sa.String(80), False), ("event_data", sa.JSON(), False), ("created_at", sa.DateTime(timezone=True), False)],
        "answer_evaluations": [("id", sa.Integer(), True), ("user_id", sa.Integer(), False), ("material_id", sa.Integer(), False), ("question", sa.Text(), False), ("extracted_answer", sa.Text(), False), ("evaluation_result", sa.JSON(), False), ("created_at", sa.DateTime(timezone=True), False)],
    }.items():
        fields = [sa.Column(name, typ, primary_key=primary) for name, typ, primary in columns]
        op.create_table(table, *fields)
        for name, _, primary in columns:
            if name.endswith("_id"):
                op.create_index(f"ix_{table}_{name}", table, [name])


def downgrade():
    for table in ["answer_evaluations", "learning_events", "study_plans", "summaries", "quiz_attempts", "quizzes", "study_materials", "messages", "conversations", "learning_profiles", "users"]:
        op.drop_table(table)
