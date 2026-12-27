from pathlib import Path

from src.execution.run_registry import save_run, load_run_markdown, runs_dir


def test_save_and_load_run(tmp_path, monkeypatch):
    monkeypatch.setenv("FUNCTIONAL_CASES_ROOT_FOR_TEST", str(tmp_path))
    # 若实现用 project_root 参数则直接传入 tmp_path
    run_id = save_run(
        project_root=tmp_path,
        markdown="# x\n##### 用例ID：登录_01\n##### 操作步骤：\n1. 打开\n##### 预期结果：\n1. 成功\n",
        xmind_path=str(tmp_path / "a.xmind"),
        source_name="注册模块需求.md",
    )
    assert run_id
    md_path = load_run_markdown(tmp_path, run_id)
    assert md_path.is_file()
    assert "登录_01" in md_path.read_text(encoding="utf-8")
