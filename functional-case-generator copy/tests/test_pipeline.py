from pathlib import Path

from src.execution.job_store import JobStore
from src.execution.pipeline import run_execution_job

_SAMPLE_MD = (
    "##### 用例ID：A_01\n##### 优先级：P0\n##### 功能点：F\n"
    "##### 用例依赖：无\n##### 操作步骤：\n1. 点\n##### 预期结果：\n1. 好\n"
)


def _setup_run_and_ui(tmp_path, *, write_md=True):
    runs = tmp_path / "runs" / "r1"
    runs.mkdir(parents=True)
    if write_md:
        (runs / "functional_cases.md").write_text(_SAMPLE_MD, encoding="utf-8")
    ui_root = tmp_path / "ui-aitest"
    (ui_root / "tests").mkdir(parents=True)
    (ui_root / "tests" / "test_ui_cases.py").write_text("# stub\n", encoding="utf-8")
    return ui_root


def _ok_chat(prompt, system_prompt=None):
    return (
        "# A\nid: A_01\nbase_url: ${BASE_URL}\n\n"
        "## 场景说明\ns\n\n## 步骤\n1. 点\n2. 断言：好\n"
    )


def _ok_pytest(**kwargs):
    report = kwargs["report_html"]
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("<html>ok</html>", encoding="utf-8")
    return {"exit_code": 0, "stdout_tail": "", "stderr_tail": "", "report_path": str(report)}


def test_pipeline_happy_path(tmp_path, monkeypatch):
    ui_root = _setup_run_and_ui(tmp_path)
    store = JobStore()
    jid = store.create(run_id="r1", base_url="http://demo.local")

    run_execution_job(
        store=store,
        job_id=jid,
        project_root=tmp_path,
        ui_aitest_root=ui_root,
        chat_fn=_ok_chat,
        run_pytest_fn=_ok_pytest,
        runs_root=tmp_path / "runs",
    )
    job = store.get(jid)
    assert job["status"] == "done"
    assert job["rewrite"]["ok"] == 1
    assert job["execution"]["exit_code"] == 0
    assert job["report_url"].endswith("/execute-reports/" + jid + "/report.html")


def test_pipeline_rewrite_all_failed(tmp_path):
    ui_root = _setup_run_and_ui(tmp_path)
    store = JobStore()
    jid = store.create(run_id="r1", base_url="http://demo.local")
    pytest_calls = {"n": 0}

    def always_fail_chat(prompt, system_prompt=None):
        raise RuntimeError("llm down")

    def counting_pytest(**kwargs):
        pytest_calls["n"] += 1
        return _ok_pytest(**kwargs)

    run_execution_job(
        store=store,
        job_id=jid,
        project_root=tmp_path,
        ui_aitest_root=ui_root,
        chat_fn=always_fail_chat,
        run_pytest_fn=counting_pytest,
        runs_root=tmp_path / "runs",
    )
    job = store.get(jid)
    assert job["status"] == "failed"
    assert job["message"] == "全部用例改写失败"
    assert job["rewrite"]["ok"] == 0
    assert job["report_url"] == ""
    assert pytest_calls["n"] == 0


def test_pipeline_missing_markdown(tmp_path):
    ui_root = _setup_run_and_ui(tmp_path, write_md=False)
    store = JobStore()
    jid = store.create(run_id="r1", base_url="http://demo.local")
    pytest_calls = {"n": 0}

    def counting_pytest(**kwargs):
        pytest_calls["n"] += 1
        return _ok_pytest(**kwargs)

    run_execution_job(
        store=store,
        job_id=jid,
        project_root=tmp_path,
        ui_aitest_root=ui_root,
        chat_fn=_ok_chat,
        run_pytest_fn=counting_pytest,
        runs_root=tmp_path / "runs",
    )
    job = store.get(jid)
    assert job["status"] == "failed"
    assert "功能用例不存在" in job["message"]
    assert job["report_url"] == ""
    assert pytest_calls["n"] == 0


def test_pipeline_pytest_exception_clears_report_url(tmp_path):
    ui_root = _setup_run_and_ui(tmp_path)
    store = JobStore()
    jid = store.create(run_id="r1", base_url="http://demo.local")

    def boom_pytest(**kwargs):
        raise RuntimeError("pytest boom")

    run_execution_job(
        store=store,
        job_id=jid,
        project_root=tmp_path,
        ui_aitest_root=ui_root,
        chat_fn=_ok_chat,
        run_pytest_fn=boom_pytest,
        runs_root=tmp_path / "runs",
    )
    job = store.get(jid)
    assert job["status"] == "failed"
    assert "pytest 执行异常" in job["message"]
    assert job["report_url"] == ""


def test_pipeline_base_url_from_dotenv(tmp_path):
    ui_root = _setup_run_and_ui(tmp_path)
    (ui_root / ".env").write_text("BASE_URL=http://from.env\n", encoding="utf-8")
    store = JobStore()
    jid = store.create(run_id="r1", base_url="")
    captured = {}

    def capture_pytest(**kwargs):
        captured["env"] = kwargs["env"]
        return _ok_pytest(**kwargs)

    run_execution_job(
        store=store,
        job_id=jid,
        project_root=tmp_path,
        ui_aitest_root=ui_root,
        chat_fn=_ok_chat,
        run_pytest_fn=capture_pytest,
        runs_root=tmp_path / "runs",
    )
    job = store.get(jid)
    assert job["status"] == "done"
    assert captured["env"]["BASE_URL"] == "http://from.env"


def test_pipeline_pytest_nonzero_still_done(tmp_path):
    ui_root = _setup_run_and_ui(tmp_path)
    store = JobStore()
    jid = store.create(run_id="r1", base_url="http://demo.local")

    def fail_exit_pytest(**kwargs):
        report = kwargs["report_html"]
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("<html>fail</html>", encoding="utf-8")
        return {
            "exit_code": 1,
            "stdout_tail": "1 passed, 1 failed",
            "stderr_tail": "",
            "report_path": str(report),
        }

    run_execution_job(
        store=store,
        job_id=jid,
        project_root=tmp_path,
        ui_aitest_root=ui_root,
        chat_fn=_ok_chat,
        run_pytest_fn=fail_exit_pytest,
        runs_root=tmp_path / "runs",
    )
    job = store.get(jid)
    assert job["status"] == "done"
    assert job["execution"]["exit_code"] == 1
    assert job["execution"]["passed"] == 1
    assert job["execution"]["failed"] == 1
