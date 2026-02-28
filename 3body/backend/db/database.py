"""SQLite database setup via SQLAlchemy."""

import logging
import os

from sqlalchemy import create_engine, text, inspect
from sqlalchemy.orm import sessionmaker

from backend.config import DB_PATH, DB_URL

logger = logging.getLogger(__name__)


def _ensure_data_dir():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)


engine = None
SessionLocal = None


def init_db():
    """Create engine, session factory, and all tables."""
    global engine, SessionLocal

    _ensure_data_dir()

    engine = create_engine(
        DB_URL,
        connect_args={"check_same_thread": False},
        echo=False,
    )
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    from backend.db.models import Base
    Base.metadata.create_all(bind=engine)

    # Auto-migrate: add missing columns to existing tables
    _auto_migrate()

    # Seed default risk settings if empty
    _seed_defaults()

    logger.info("Database initialized at %s", DB_PATH)


def get_session():
    """Return a new DB session."""
    return SessionLocal()


def _auto_migrate():
    """Add missing columns to existing SQLite tables.

    SQLAlchemy's create_all only creates NEW tables; it won't alter existing ones.
    This function inspects each table and adds any columns defined in the ORM
    model that don't yet exist in the DB schema.
    """
    from backend.db.models import Base

    inspector = inspect(engine)
    with engine.connect() as conn:
        for table_name, table in Base.metadata.tables.items():
            if not inspector.has_table(table_name):
                continue
            existing_cols = {c["name"] for c in inspector.get_columns(table_name)}
            for col in table.columns:
                if col.name not in existing_cols:
                    col_type = col.type.compile(engine.dialect)
                    default_val = ""
                    if col.default is not None:
                        dv = col.default.arg
                        if callable(dv):
                            dv = dv()
                        if isinstance(dv, str):
                            default_val = f" DEFAULT '{dv}'"
                        else:
                            default_val = f" DEFAULT {dv}"
                    elif col.nullable:
                        default_val = " DEFAULT NULL"
                    stmt = f"ALTER TABLE {table_name} ADD COLUMN {col.name} {col_type}{default_val}"
                    conn.execute(text(stmt))
                    logger.info("Auto-migrated: %s.%s (%s)", table_name, col.name, col_type)
        conn.commit()


def _seed_defaults():
    """Insert default risk_settings and strategy_settings rows if empty."""
    from backend.db.models import RiskSettingsRow, StrategySettingsRow
    from backend.config import (
        DEFAULT_CAPITAL_PER_TRADE,
        DEFAULT_FEE_RATE,
        DEFAULT_SLIPPAGE,
        DEFAULT_MIN_RR,
        DEFAULT_LEVERAGE,
    )

    session = SessionLocal()
    try:
        if session.query(RiskSettingsRow).first() is None:
            row = RiskSettingsRow(
                capital_per_trade_usd=DEFAULT_CAPITAL_PER_TRADE,
                fee_rate_percent=DEFAULT_FEE_RATE,
                slippage_percent=DEFAULT_SLIPPAGE,
                min_rr=DEFAULT_MIN_RR,
                max_one_position=True,
                allow_trade_if_profit_gt_fees=True,
                leverage=DEFAULT_LEVERAGE,
            )
            session.add(row)
            session.commit()
            logger.info("Seeded default risk settings")

        if session.query(StrategySettingsRow).first() is None:
            session.add(StrategySettingsRow())
            session.commit()
            logger.info("Seeded default strategy settings")
    finally:
        session.close()
