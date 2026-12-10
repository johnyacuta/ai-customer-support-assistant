from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.database.connection import create_database_engine, create_session_factory
from app.database.models import Base, Conversation, Message


def test_application_startup_creates_conversation_and_message_tables(
    test_client,
    database_engine,
) -> None:
    assert test_client.get("/health").status_code == 200
    table_names = set(inspect(database_engine).get_table_names())

    assert table_names == {"conversations", "messages", "escalation_tickets"}


def test_conversation_and_message_models_persist(database_engine, test_client) -> None:
    assert test_client.get("/health").status_code == 200
    session_factory = create_session_factory(database_engine)
    with session_factory() as session:
        conversation = Conversation(session_id="test-session")
        conversation.messages.append(Message(role="user", content="Hello"))
        session.add(conversation)
        session.commit()

        stored = session.get(Conversation, conversation.id)
        assert stored is not None
        message_content = stored.messages[0].content

    assert message_content == "Hello"


def test_database_engine_creates_sqlite_parent_directory(tmp_path) -> None:
    database_path = tmp_path / "nested" / "app.db"
    engine = create_database_engine(f"sqlite:///{database_path}")

    try:
        assert database_path.parent.is_dir()
    finally:
        engine.dispose()


def test_sqlite_engine_enforces_foreign_keys(database_engine) -> None:
    with database_engine.connect() as connection:
        foreign_keys = connection.execute(text("PRAGMA foreign_keys")).scalar_one()

    assert foreign_keys == 1


def test_database_rejects_message_for_unknown_conversation(
    initialized_database_engine,
) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        session.add(Message(conversation_id=999, role="user", content="Hello"))

        try:
            session.commit()
        except IntegrityError:
            session.rollback()
        else:
            raise AssertionError("Expected foreign-key violation")


def test_database_rejects_invalid_message_role(initialized_database_engine) -> None:
    session_factory = create_session_factory(initialized_database_engine)
    with session_factory() as session:
        conversation = Conversation(session_id="invalid-role")
        session.add(conversation)
        session.commit()
        session.add(
            Message(
                conversation_id=conversation.id,
                role="system",
                content="Not allowed",
            )
        )

        try:
            session.commit()
        except IntegrityError:
            session.rollback()
        else:
            raise AssertionError("Expected role constraint violation")


def test_existing_database_does_not_add_sources_column(tmp_path) -> None:
    database_path = tmp_path / "legacy.db"
    engine = create_database_engine(f"sqlite:///{database_path}")
    with engine.begin() as connection:
        connection.execute(
            text(
                """
                CREATE TABLE conversations (
                    id INTEGER PRIMARY KEY,
                    session_id VARCHAR(128) NOT NULL UNIQUE,
                    user_id VARCHAR(128),
                    status VARCHAR(32) NOT NULL,
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL
                )
                """
            )
        )
        connection.execute(
            text(
                """
                CREATE TABLE messages (
                    id INTEGER PRIMARY KEY,
                    conversation_id INTEGER NOT NULL,
                    role VARCHAR(32) NOT NULL,
                    content TEXT NOT NULL,
                    created_at DATETIME NOT NULL,
                    FOREIGN KEY(conversation_id) REFERENCES conversations(id)
                        ON DELETE CASCADE
                )
                """
            )
        )

    try:
        columns = {
            column["name"]
            for column in inspect(engine).get_columns("messages")
        }
        assert "sources" not in columns
    finally:
        engine.dispose()


def test_create_all_adds_escalation_table_to_existing_database(tmp_path) -> None:
    database_path = tmp_path / "existing.db"
    engine = create_database_engine(f"sqlite:///{database_path}")
    with engine.begin() as connection:
        connection.execute(
            text(
                """
                CREATE TABLE conversations (
                    id INTEGER PRIMARY KEY,
                    session_id VARCHAR(128) NOT NULL UNIQUE,
                    user_id VARCHAR(128),
                    status VARCHAR(32) NOT NULL,
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL
                )
                """
            )
        )

    try:
        Base.metadata.create_all(bind=engine)
        table_names = set(inspect(engine).get_table_names())

        assert "escalation_tickets" in table_names
    finally:
        engine.dispose()
