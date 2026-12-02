import os
import time

from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://mboa:mboa@db:5432/mboa",
)

# Connection pool tuned for a long-running API server sitting next to PostgreSQL.
# pool_use_lifo reuses the hottest connections first, which keeps the number of
# open server-side connections low and reduces cold-start latency.
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_size=int(os.getenv("DB_POOL_SIZE", "10")),
    max_overflow=int(os.getenv("DB_MAX_OVERFLOW", "20")),
    pool_timeout=float(os.getenv("DB_POOL_TIMEOUT", "30")),
    pool_recycle=int(os.getenv("DB_POOL_RECYCLE", "1800")),
    pool_use_lifo=True,
    future=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
Base = declarative_base()


# Indexes are created explicitly so they are also applied to databases that
# already exist (create_all only creates missing tables, not missing indexes).
INDEX_STATEMENTS = [
    "CREATE INDEX IF NOT EXISTS ix_employers_name ON employers (name)",
    "CREATE INDEX IF NOT EXISTS ix_employers_email ON employers (email)",
    "CREATE INDEX IF NOT EXISTS ix_talents_name ON talents (name)",
    "CREATE INDEX IF NOT EXISTS ix_talents_email ON talents (email)",
    "CREATE INDEX IF NOT EXISTS ix_talents_location ON talents (location)",
    "CREATE INDEX IF NOT EXISTS ix_talents_availability ON talents (availability)",
    "CREATE INDEX IF NOT EXISTS ix_talents_match ON talents (match DESC)",
    "CREATE INDEX IF NOT EXISTS ix_jobs_employer_id ON jobs (employer_id)",
    "CREATE INDEX IF NOT EXISTS ix_jobs_category ON jobs (category)",
    "CREATE INDEX IF NOT EXISTS ix_jobs_status ON jobs (status)",
    "CREATE INDEX IF NOT EXISTS ix_jobs_contract ON jobs (contract)",
    "CREATE INDEX IF NOT EXISTS ix_jobs_remote ON jobs (remote)",
    "CREATE INDEX IF NOT EXISTS ix_jobs_published_days_ago ON jobs (published_days_ago)",
    "CREATE INDEX IF NOT EXISTS ix_jobs_status_contract ON jobs (status, contract)",
    "CREATE INDEX IF NOT EXISTS ix_applications_job_id ON applications (job_id)",
    "CREATE INDEX IF NOT EXISTS ix_applications_employer_id ON applications (employer_id)",
    "CREATE INDEX IF NOT EXISTS ix_applications_talent_id ON applications (talent_id)",
    "CREATE INDEX IF NOT EXISTS ix_applications_created_at ON applications (created_at DESC)",
    "CREATE INDEX IF NOT EXISTS ix_applications_job_talent ON applications (job_id, talent_id)",
    "CREATE INDEX IF NOT EXISTS ix_pipeline_talent_id ON pipeline_candidates (talent_id)",
    "CREATE INDEX IF NOT EXISTS ix_pipeline_status ON pipeline_candidates (status)",
    "CREATE INDEX IF NOT EXISTS ix_pipeline_employer_id ON pipeline_candidates (employer_id)",
    "CREATE INDEX IF NOT EXISTS ix_pipeline_employer_status ON pipeline_candidates (employer_id, status)",
    "CREATE INDEX IF NOT EXISTS ix_pipeline_created_at ON pipeline_candidates (created_at DESC)",
    "CREATE INDEX IF NOT EXISTS ix_messages_conversation_id ON messages (conversation_id)",
    "CREATE INDEX IF NOT EXISTS ix_messages_conversation_pk ON messages (conversation_id, pk)",
    "CREATE INDEX IF NOT EXISTS ix_messages_read ON messages (read)",
    "CREATE INDEX IF NOT EXISTS ix_conversations_unread ON conversations (unread)",
    "CREATE INDEX IF NOT EXISTS ix_conversations_category ON conversations (category)",
    "CREATE INDEX IF NOT EXISTS ix_conversations_last_message_at ON conversations (last_message_at DESC)",
    "CREATE INDEX IF NOT EXISTS ix_notifications_unread ON notifications (unread)",
    "CREATE INDEX IF NOT EXISTS ix_team_members_email ON team_members (email)",
    "CREATE INDEX IF NOT EXISTS ix_team_members_status ON team_members (status)",
    "CREATE INDEX IF NOT EXISTS ix_team_members_employer_id ON team_members (employer_id)",
    "CREATE INDEX IF NOT EXISTS ix_contact_messages_created_at ON contact_messages (created_at DESC)",
    "CREATE INDEX IF NOT EXISTS ix_jobs_location ON jobs (location)",
    "CREATE INDEX IF NOT EXISTS ix_jobs_title ON jobs (title)",
    "CREATE INDEX IF NOT EXISTS ix_jobs_urgent ON jobs (urgent)",
    "CREATE INDEX IF NOT EXISTS ix_applications_status ON applications (status)",
    "CREATE INDEX IF NOT EXISTS ix_applications_company ON applications (company)",
    "CREATE INDEX IF NOT EXISTS ix_notifications_type ON notifications (type)",
    "CREATE INDEX IF NOT EXISTS ix_notifications_unread_type ON notifications (unread, type)",
    "CREATE INDEX IF NOT EXISTS ix_talents_verified ON talents (verified)",
    "CREATE INDEX IF NOT EXISTS ix_talents_remote ON talents (remote)",
    "CREATE INDEX IF NOT EXISTS ix_users_email ON users (email)",
    "CREATE INDEX IF NOT EXISTS ix_users_role ON users (role)",
    "CREATE INDEX IF NOT EXISTS ix_shortlist_employer_created ON talent_shortlists (employer_id, created_at DESC)",
    "CREATE INDEX IF NOT EXISTS ix_contact_request_employer_talent ON talent_contact_requests (employer_id, talent_id)",
    "CREATE INDEX IF NOT EXISTS ix_contact_request_status ON talent_contact_requests (status)",
]

# Trigram indexes make the ILIKE searches used by the jobs / talents endpoints
# fast even when the table grows. pg_trgm may be unavailable on managed
# PostgreSQL, so a failure here must never block startup.
TRIGRAM_STATEMENTS = [
    "CREATE EXTENSION IF NOT EXISTS pg_trgm",
    "CREATE INDEX IF NOT EXISTS ix_jobs_title_trgm ON jobs USING gin (title gin_trgm_ops)",
    "CREATE INDEX IF NOT EXISTS ix_jobs_category_trgm ON jobs USING gin (category gin_trgm_ops)",
    "CREATE INDEX IF NOT EXISTS ix_talents_name_trgm ON talents USING gin (name gin_trgm_ops)",
    "CREATE INDEX IF NOT EXISTS ix_talents_title_trgm ON talents USING gin (title gin_trgm_ops)",
]


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def wait_for_database(max_attempts: int = 30, delay: float = 2.0) -> None:
    last_error = None
    for _ in range(max_attempts):
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            return
        except Exception as exc:  # pragma: no cover - startup resilience
            last_error = exc
            time.sleep(delay)
    raise RuntimeError(f"Base de données indisponible: {last_error}")


def _apply_statements(statements) -> None:
    with engine.begin() as connection:
        for statement in statements:
            try:
                connection.execute(text(statement))
            except Exception:  # pragma: no cover - index best effort
                continue


def ensure_indexes() -> None:
    _apply_statements(INDEX_STATEMENTS)
    _apply_statements(TRIGRAM_STATEMENTS)


def ensure_columns() -> None:
    # create_all ne modifie pas les tables existantes : les colonnes ajoutées
    # après la première mise en production doivent être migrées explicitement.
    _apply_statements(
        [
            "ALTER TABLE talents ADD COLUMN IF NOT EXISTS email VARCHAR",
            "ALTER TABLE talents ADD COLUMN IF NOT EXISTS phone VARCHAR",
            "ALTER TABLE talents ADD COLUMN IF NOT EXISTS public_profile BOOLEAN DEFAULT TRUE",
            "ALTER TABLE talents ADD COLUMN IF NOT EXISTS contactable BOOLEAN DEFAULT TRUE",
            "ALTER TABLE talents ADD COLUMN IF NOT EXISTS profile_views INTEGER DEFAULT 0",
            "UPDATE talents SET profile_views = reviews * 8 + 24 WHERE profile_views = 0 AND reviews > 0",
            "ALTER TABLE employers ADD COLUMN IF NOT EXISTS email VARCHAR",
            "ALTER TABLE employers ADD COLUMN IF NOT EXISTS phone VARCHAR",
            "ALTER TABLE employers ADD COLUMN IF NOT EXISTS rccm VARCHAR",
            "ALTER TABLE employers ADD COLUMN IF NOT EXISTS banned BOOLEAN DEFAULT FALSE",
            "ALTER TABLE employers ADD COLUMN IF NOT EXISTS ban_reason TEXT",
            "ALTER TABLE talents ADD COLUMN IF NOT EXISTS banned BOOLEAN DEFAULT FALSE",
            "ALTER TABLE talents ADD COLUMN IF NOT EXISTS ban_reason TEXT",
            "ALTER TABLE talents ADD COLUMN IF NOT EXISTS portfolio JSONB DEFAULT '{}'::jsonb",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS banned BOOLEAN DEFAULT FALSE",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS ban_reason TEXT",
            "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS employer_id VARCHAR",
            "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS link VARCHAR",
            "CREATE INDEX IF NOT EXISTS ix_notifications_employer_id ON notifications (employer_id)",
            "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS price_min VARCHAR",
            "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS price_max VARCHAR",
            "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS submitted_at TIMESTAMP DEFAULT NOW()",
            "ALTER TABLE pipeline_candidates ADD COLUMN IF NOT EXISTS employer_id VARCHAR",
            "ALTER TABLE pipeline_candidates ADD COLUMN IF NOT EXISTS created_at TIMESTAMP",
            "ALTER TABLE team_members ADD COLUMN IF NOT EXISTS employer_id VARCHAR",
            "ALTER TABLE applications ADD COLUMN IF NOT EXISTS employer_id VARCHAR",
            "ALTER TABLE messages ADD COLUMN IF NOT EXISTS read BOOLEAN DEFAULT FALSE",
            "ALTER TABLE conversations ADD COLUMN IF NOT EXISTS last_message_at TIMESTAMP",
            "ALTER TABLE conversations ADD COLUMN IF NOT EXISTS participants JSONB DEFAULT '[]'::jsonb",
            "ALTER TABLE conversations ADD COLUMN IF NOT EXISTS talent_id VARCHAR",
            "ALTER TABLE conversations ADD COLUMN IF NOT EXISTS employer_id VARCHAR",
            "ALTER TABLE conversations ADD COLUMN IF NOT EXISTS talent_name VARCHAR",
            "ALTER TABLE conversations ADD COLUMN IF NOT EXISTS employer_name VARCHAR",
            "ALTER TABLE conversations ADD COLUMN IF NOT EXISTS participant_ids JSONB DEFAULT '[]'::jsonb",
            "ALTER TABLE conversations ADD COLUMN IF NOT EXISTS favorite BOOLEAN DEFAULT FALSE",
            "ALTER TABLE conversations ADD COLUMN IF NOT EXISTS archived BOOLEAN DEFAULT FALSE",
            "UPDATE conversations SET participant_ids = jsonb_build_array(id) WHERE participant_ids IS NULL OR participant_ids = '[]'::jsonb",
            "UPDATE conversations SET talent_id = id WHERE talent_id IS NULL AND id LIKE 'talent-%'",
            "UPDATE conversations SET employer_id = id WHERE employer_id IS NULL AND id LIKE 'emp-%'",
            "ALTER TABLE messages ADD COLUMN IF NOT EXISTS sender_role VARCHAR",
            "ALTER TABLE messages ADD COLUMN IF NOT EXISTS read_at TIMESTAMP",
            "ALTER TABLE messages ADD COLUMN IF NOT EXISTS status VARCHAR DEFAULT 'SENT'",
            "ALTER TABLE messages ADD COLUMN IF NOT EXISTS card_metadata JSONB DEFAULT '{}'::jsonb",
            "ALTER TABLE messages ADD COLUMN IF NOT EXISTS reactions JSONB DEFAULT '{}'::jsonb",
            # Rattache les anciennes lignes à leur entreprise / activité réelle
            # pour que le cloisonnement des candidatures et le tri des messages
            # s'appliquent aussi aux bases déjà existantes.
            (
                "UPDATE applications a SET employer_id = j.employer_id "
                "FROM jobs j WHERE a.job_id = j.id AND a.employer_id IS NULL"
            ),
            (
                "UPDATE pipeline_candidates pc SET employer_id = j.employer_id "
                "FROM jobs j WHERE pc.employer_id IS NULL AND pc.job_title = j.title"
            ),

            (
                "UPDATE conversations c SET last_message_at = m.max_created "
                "FROM (SELECT conversation_id, MAX(created_at) AS max_created "
                "FROM messages GROUP BY conversation_id) m "
                "WHERE c.id = m.conversation_id AND c.last_message_at IS NULL"
            ),
        ]
    )


def init_database() -> None:
    import models  # noqa: F401 - enregistre les modèles auprès de Base

    # Aucune donnée n'est injectée : la base reste vierge jusqu'à ce que
    # l'utilisateur ajoute ses propres données de test.
    wait_for_database()
    Base.metadata.create_all(bind=engine)
    ensure_columns()
    ensure_indexes()
