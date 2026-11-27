from tutoria.store import Store, pseudonymize


def test_file_store_creates_parent_directory_and_enables_wal(tmp_path):
    path = tmp_path / "nested" / "tutoria.db"
    store = Store(str(path))
    try:
        assert path.exists()
        assert store.ping()
        mode = store._conn.execute("PRAGMA journal_mode").fetchone()[0]
        assert mode.lower() == "wal"
    finally:
        store.close()


def test_file_store_persists_between_connections(tmp_path):
    path = tmp_path / "tutoria.db"
    store = Store(str(path))
    store.increment_attempts("ana", "ej04")
    store.log_interaction(student="ana", exercise="ej04", intent="depuracion", level=0,
                          query="error", reply="pista")
    store.close()

    reopened = Store(str(path))
    try:
        assert reopened.get_attempts("ana", "ej04") == 1
        assert reopened.summary()["total_interactions"] == 1
    finally:
        reopened.close()


def test_memory_store_works_without_files(tmp_path):
    store = Store(":memory:")
    try:
        assert store.ping()
        store.increment_attempts("ana", "ej01")
        assert store.get_attempts("ana", "ej01") == 1
    finally:
        store.close()


def test_store_context_manager_closes_connection(tmp_path):
    with Store(str(tmp_path / "tutoria.db")) as store:
        assert store.ping()
    try:
        store.ping()
    except Exception:
        pass
    else:
        raise AssertionError("la conexión debería estar cerrada")


def test_pseudonymize_is_stable_and_salt_dependent():
    a = pseudonymize("ana", "sal-1")
    assert a == pseudonymize("ana", "sal-1")
    assert a != pseudonymize("ana", "sal-2")
    assert "ana" not in a
