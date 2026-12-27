from src.execution.job_store import JobStore


def test_job_lifecycle():
    store = JobStore()
    jid = store.create(run_id="r1", base_url="http://example.com")
    assert store.get(jid)["status"] == "pending"
    store.update(jid, status="rewriting")
    assert store.get(jid)["status"] == "rewriting"
    store.update(jid, status="done", execution={"passed": 1, "failed": 0, "exit_code": 0})
    assert store.get(jid)["execution"]["passed"] == 1


def test_create_initial_fields():
    store = JobStore()
    jid = store.create(run_id="r1", base_url="http://example.com")
    job = store.get(jid)
    assert job["job_id"] == jid
    assert job["rewrite"] == {"total": 0, "ok": 0, "failed": 0}
    assert job["execution"] == {"passed": 0, "failed": 0, "exit_code": None}
    assert job["report_url"] == ""
    assert job["run_id"] == "r1"
    assert job["base_url"] == "http://example.com"


def test_get_returns_deepcopy():
    store = JobStore()
    jid = store.create(run_id="r1")
    job = store.get(jid)
    job["execution"]["passed"] = 99
    assert store.get(jid)["execution"]["passed"] == 0
