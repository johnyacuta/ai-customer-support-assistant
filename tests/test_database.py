from sqlalchemy import inspect

from app.database.connection import create_database_engine, create_session_factory
from app.database.models import Conversation, Message


def test_application_startup_creates_conversation_and_message_tables(
    test_client,
    database_engine,
) -> None:
    assert test_client.get("/health").status_code == 200
    table_names = set(inspect(database_engine).get_table_names())

    assert table_names == {"conversations", "messages"}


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
