# generated/

本目录为**场景化生成产物**，权威源为 `flows/*.yaml`。

| 路径 | 说明 |
|------|------|
| `flows/all-mall-flows.yaml` | **批量权威合集**（P0、F1～F6） |
| `flows/all-mall-flows.md` | 合集人读文档 |
| `flows/P0-*.yaml` 等 | 单场景拆分（可用 `merge` 合成合集） |
| `data/fallbacks.json` | 公共兜底数据（地址、密码等） |
| `tests/test_flow_*.py` | 按场景生成的 pytest |
| `tests/test_flow_all_mall.py` | 合集参数化批量用例（**共享同一注册账号**） |

**账号约定：** P0 注册一次；F1～F6 通过 `includes: [P0]` 复用。日志中有 `register user=<手机号>`，便于后台核对。F4 删除地址默认 `skip_if: manual` 不执行。

重新生成：

```powershell
cd api-aitest
python -m tools.cli merge   # 单场景 → 合集
python -m tools.cli all
pytest generated/tests/test_flow_all_mall.py -v
```

勿将本目录内容当作手工维护的唯一源；修改场景请改 YAML 后重新 `all`。
手工对照用例仍在 `../tests/`（如 `test_order_flow.py`）。
