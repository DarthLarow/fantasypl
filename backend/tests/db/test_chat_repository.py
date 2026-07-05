from app.db.chat_repository import load_recent_messages, save_message


def test_save_and_load_round_trips_role_and_content(db_conn):
    save_message(db_conn, "default", "user", "How's my squad looking?")
    save_message(db_conn, "default", "assistant", "Looking solid.", actions={"captain": "X"})

    messages = load_recent_messages(db_conn, "default")
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert messages[0]["content"] == "How's my squad looking?"
    assert messages[1]["content"] == "Looking solid."


def test_load_recent_messages_respects_limit_and_chronological_order(db_conn):
    for i in range(15):
        save_message(db_conn, "default", "user", f"message {i}")

    messages = load_recent_messages(db_conn, "default", limit=5)
    assert len(messages) == 5
    assert [m["content"] for m in messages] == [f"message {i}" for i in range(10, 15)]


def test_load_recent_messages_scoped_to_manager_id(db_conn):
    save_message(db_conn, "default", "user", "mine")
    save_message(db_conn, "some-bot-id", "user", "not mine")

    messages = load_recent_messages(db_conn, "default")
    assert [m["content"] for m in messages] == ["mine"]
