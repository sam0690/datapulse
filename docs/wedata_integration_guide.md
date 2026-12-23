# Tencent Cloud WeData Integration Guide

Goal: monitor Tencent Cloud WeData workflows the same way the project already monitors Apache Airflow DAGs. A failed WeData run should open an incident, collect logs as evidence, and be able to trigger automation workflows (for example, a rerun).

---

## Background: the first attempt

WeData was built once before, in commit `0fdee38` (2026-10-26), and reverted in commit `6459285` 40 minutes later. It can't be reused as it was:

1. **It was a separate system.** It had its own tables (`wedata_*`), its own service and its own UI. Detection, incidents, automation and connector metrics all get to Airflow through one function, `airflow_service.adapter_for(conn)`. Incidents also link to `airflow_connections` / `monitored_dags` in the database. A separate WeData system could list tasks, but it would never open an incident or run a remediation workflow.
2. **It guessed at Tencent's responses.** It reads fields like `item.get("Rows") or item.get("Items")` and `item.get("TaskId") or item.get("Id")`, uses the older `2021-08-20` API, and was never tested against a real account.

The old code is still useful as a reference:

```
git show 0fdee38:backend/app/orchestration/wedata/base.py
git show 0fdee38:backend/app/orchestration/wedata/mock.py
git show 0fdee38:frontend/src/pages/connections/WeDataConnectionForm.jsx
```

Your local databases are clean: no leftover WeData tables, and all are at Alembic revision `202611121200`.

## Approach

Make WeData a second platform behind the existing `AirflowAdapter` interface (`app/orchestration/airflow/base.py`):

| Airflow concept | WeData equivalent |
|---|---|
| Connection | WeData project in a region, using a SecretId / SecretKey |
| DAG (`dag_id`) | Workflow (workflow ID) |
| DAG run (`run_id`) | All task instances of a workflow for one scheduled time |
| Task instance | Task instance |
| `try_number` | Instance lifecycle number (rerun count) |
| Clear task (retry) | Rerun instance |
| Pause DAG | Freeze workflow |

Once `adapter_for()` can return a WeData adapter, these parts work for WeData without changes: the connection monitor, the DAG/workflow sync, detection (failures and SLA), evidence collection, incidents, automation blocks, the Log Analyzer and the dashboard.

---

## Step 0: Set up Tencent Cloud

1. In **CAM**, create a sub-user that can only call the API (no console login).
2. Give it read-only WeData access. Add WeData operations permission only if you want automatic reruns.
3. Note four values:
   - **SecretId**
   - **SecretKey**
   - **Region**, for example `ap-guangzhou` or `ap-singapore`
   - **WeData Project ID**
4. Pick the endpoint:
   - China site: `wedata.tencentcloudapi.com`
   - International site: `wedata.intl.tencentcloudapi.com`

## Step 1: Add the Tencent SDK

```
cd backend
uv add tencentcloud-sdk-python-common
```

Don't write the TC3-HMAC-SHA256 request signing yourself; the old version did. The SDK's `CommonClient` can call any WeData action by name with plain JSON, so you don't need its generated models:

```python
from tencentcloud.common import credential
from tencentcloud.common.common_client import CommonClient

client = CommonClient("wedata", "2025-08-06", credential.Credential(secret_id, secret_key), region)
resp = client.call_json("ListTaskInstances", {"ProjectId": project_id, "PageSize": 100})
```

`call_json` is synchronous. Inside the async adapter, wrap it in `anyio.to_thread.run_sync(...)`.

## Step 2: Database model and migration

**`app/orchestration/airflow/base.py`**
- Add `TC3 = "TC3"` to `AuthType`.

**`app/models/airflow.py`**
- Add a `Platform` enum with the values `AIRFLOW` and `WEDATA`.
- On `AirflowConnection`, add these columns:
  - `platform`: not null, server default `'AIRFLOW'`
  - `region`: `String(32)`, nullable
  - `project_id`: `String(64)`, nullable

Reuse the existing columns for WeData:

| Existing column | WeData meaning |
|---|---|
| `base_url` | `https://wedata.tencentcloudapi.com` (or the intl endpoint) |
| `username` | SecretId |
| `encrypted_secret` | SecretKey (already encrypted with Fernet) |
| `auth_type` | `TC3` |

**Migration:** add `alembic/versions/2026_12_04_1200-wedata_platform.py` with `down_revision = "202611121200"`. It should only add columns. Use `op.batch_alter_table(...)` so it works on SQLite. Back up the `.db` files first, the same way as the `.bak-20261112` copies.

## Step 3: The WeData adapter (the main piece of work)

Create the package `app/orchestration/wedata/`:

```
__init__.py
client.py   # LiveWeDataAdapter: implements every AirflowAdapter method
mock.py     # MockWeDataAdapter: canned workflows, runs and logs for demos and tests
states.py   # WeData state -> app state mapping, plus instance -> run grouping
```

### Method mapping (API version 2025-08-06)

| Adapter method | WeData API | Notes |
|---|---|---|
| `probe()` | Any cheap call with `PageSize=1` | Return a `ConnectionTestResult` with the latency |
| `list_dags()` | Workflow list (`ListWorkflows` or `DescribeOpsWorkflows`; check the docs) | Workflow ID becomes `dag_id`, name/description becomes `description`, cron becomes `schedule_summary`, frozen becomes `is_paused` |
| `list_dag_runs(dag_id, since, limit)` | `ListTaskInstances` filtered by workflow ID and scheduled-time range | Group by scheduled time; that time is the `run_id`. Return newest first |
| `list_task_instances(dag_id, run_id)` | `ListTaskInstances` filtered by workflow and scheduled time | Each instance becomes an `AirflowTaskInstance` |
| `get_task_log(...)` | `GetTaskInstanceLog(InstanceKey, LifeRoundNum)` | Page through with the cursor, then keep only the end with `tail_text(text, max_bytes)` |
| `get_dag(dag_id)` | Workflow list or detail | `None` if not found |
| `get_dag_run(dag_id, run_id)` | `ListTaskInstances` for that scheduled time | `None` if no instances |
| `clear_task_instances(...)` | Instance rerun action | Return the IDs of the tasks that were rerun |
| `trigger_dag_run(...)` | Run-workflow action | Optional at first: raise `AirflowAdapterError` with "not supported on WeData" |
| `set_dag_paused(...)` | Freeze/unfreeze workflow | Optional at first, same as above |

### Turning instances into runs

WeData has no single "workflow run" object, so build one from the task instances:

- Group instances by `(workflow ID, scheduled time)`.
- Use the scheduled time as the run's `run_id`.
- Work out the run's overall state:
  - `failed` if any instance failed
  - `success` if every instance succeeded
  - otherwise an in-progress state, for example `running`, so `normalize_run_state` maps it to `in_progress`
- `start_date` is the earliest instance start and `end_date` is the latest instance end, set only once the run has finished.

### Mapping WeData states

Map WeData instance states onto the states in `TERMINAL_RUN_STATES` / `IN_PROGRESS_RUN_STATES` in `base.py`. Start from `normalize_wedata_state` in the old commit and check it against the real list of states in the WeData docs. Treat "killed" or "stopped" as `failed`, so detection still sees them.

### Errors

Map Tencent error codes to `ConnectionStatus`:

| Tencent error | Status |
|---|---|
| `AuthFailure.*` | `UNAUTHORIZED` |
| `UnauthorizedOperation*` | `FORBIDDEN` |
| Network or timeout (`TencentCloudSDKException` without a code, `httpx` errors) | `UNREACHABLE` |
| `ResourceNotFound*` / `InvalidParameter*` on probe | `INVALID_ENDPOINT` |
| Anything else | `AIRFLOW_ERROR` (consider renaming it `PLATFORM_ERROR` later) |

In `describe_status()`, add messages for WeData, for example "Check the SecretId/SecretKey" or "Grant the CAM user WeData read access".

## Step 4: Route connections to the right adapter

**`app/orchestration/airflow/factory.py`**
```python
def build_adapter(*, mock: bool, config: AdapterConfig, platform: Platform = Platform.AIRFLOW):
    if platform == Platform.WEDATA:
        return MockWeDataAdapter(config) if mock else LiveWeDataAdapter(config)
    ...
```

**`app/orchestration/airflow/base.py`**: add `region: str | None` and `project_id: str | None` to `AdapterConfig`.

**`app/services/airflow_service.py`**
- `adapter_for()` passes `conn.platform`, `conn.region` and `conn.project_id` through.
- `_guard_target()` checks the host against a new `WEDATA_ALLOWED_HOSTS` setting when the platform is WeData.
- `_require_credentials()` requires the SecretId (`username`) and SecretKey when `auth_type == TC3`.
- Update every other `build_adapter(...)` call the same way, including the one that tests unsaved settings (around line 301).

**`app/core/config.py`**
```python
WEDATA_ALLOWED_HOSTS: list[str] = ["wedata.tencentcloudapi.com", "wedata.intl.tencentcloudapi.com"]
WEDATA_API_VERSION: str = "2025-08-06"
```

## Step 5: Request and response schemas

**`app/schemas/airflow.py`**
- Add `platform`, `region` and `project_id` to `_TargetFields`, `AirflowConnCreate`, `AirflowConnUpdate`, `AirflowConnTestRequest` and `AirflowConnRead`.
- In `_validate_target()`, when the platform is WEDATA:
  - Skip the `/api/v1` stripping in `normalize_base_url`, but still require `https://`.
  - Require `region`, `project_id` and `username` (the SecretId).
  - Force `auth_type = TC3`.

## Step 6: Check what doesn't apply to WeData

- **Remediation** (`app/automation/remediation.py`, `app/automation/templates.py`, `app/services/automation_nodes.py`): any action the WeData adapter doesn't support (trigger or pause, at first) should be greyed out or rejected for WeData connections, not fail halfway through a run.
- **Log classifier** (`app/diagnosis/log_classifier.py`, `app/diagnosis/routing.py`): WeData jobs are mostly Spark SQL, Hive and DLC. Add their typical error patterns so failures aren't all labelled UNKNOWN, for example:
  - `AnalysisException`, `Table or view not found` (code or schema problem)
  - `Container killed by YARN`, `OutOfMemoryError` (resources)
  - `Connection refused`, `timed out` (infrastructure or network)
- **Wording**: change "DAG" to "Workflow" in text the user sees for WeData connections (incident titles, automation text).

## Step 7: Frontend

- **`pages/connections/AirflowConnectionForm.jsx`**: add a **Platform** toggle (Airflow / WeData). For WeData, show Endpoint (a dropdown of the two hosts), Region, Project ID, SecretId and SecretKey. Hide URL, auth type and password. Use the old `WeDataConnectionForm.jsx` as a layout reference.
- **`pages/connections/Catalog.jsx`**: show a platform badge on each connection. Use the label "Workflows" instead of "DAGs" for WeData.
- **`pages/connections/DagPanel.jsx`**: change only the wording; the data is the same.
- **`services/endpoints.js`**: no change needed, because the API routes don't change.

## Step 8: Tests

Add `backend/tests/test_wedata.py`:

1. **State mapping**: every WeData state maps to the expected app state.
2. **Grouping**: a mix of instances groups into the right runs with the right overall state (a failed instance makes the run failed; a running one makes it in progress).
3. **Adapter behaviour**: replace `CommonClient.call_json` with a fake that returns recorded JSON responses, then check `probe`, `list_dags`, `list_dag_runs`, `list_task_instances` and `get_task_log`, including the error-code mapping.
4. **Schema validation**: a WeData connection with no region, project ID or SecretId is rejected.
5. **End to end with the mock adapter**: create a mock WeData connection, sync workflows, monitor one, run detection over a failed run, and check that an incident with log evidence is opened. Copy the setup from `test_plan1_detection.py`.

Run:
```
cd backend
uv run pytest tests/test_wedata.py -q
uv run pytest -q
```

## Step 9: Try it

1. Back up the databases, then run `uv run alembic upgrade head`.
2. Start the backend and frontend.
3. Create a **mock** WeData connection. Check that:
   - its workflows appear in the catalog
   - they can be monitored, with an SLA and failure detection
   - a failed run opens an incident with logs
4. Create a **live** connection with the CAM sub-user and click **Test connection**.
5. Monitor one low-risk workflow first. Keep `AUTOMATION_FORCE_DRY_RUN=True` until you trust the rerun action.

---

## Before you start coding

- Two APIs are confirmed in Tencent's docs for version `2025-08-06`: `ListTaskInstances` (filters by project, workflow ID, scheduled time and state; page size 1–100) and `GetTaskInstanceLog` (looked up by `InstanceKey`, with an optional lifecycle number and cursor).
- The exact action names for **listing workflows, rerunning instances, running a workflow and freezing a workflow** were not confirmed. Look them up in the WeData API reference before writing Step 3.
- Find out why the first version was reverted. If it was something on the Tencent side, like credentials or permissions, sort it out before rebuilding.

## Suggested order of work

1. Steps 2, 4 and 5 plus the mock adapter: WeData connections work end to end with demo data.
2. Step 3, read-only methods: live monitoring and detection.
3. Step 7: the frontend.
4. Step 3, write methods, plus Step 6: automatic reruns.
5. Step 8 throughout.

## References

- [WeData API: ListTaskInstances / GetTaskInstanceLog](https://www.tencentcloud.com/document/api/1174/73827)
- [WeData API reference (instances)](https://www.tencentcloud.com/document/api/1174/69226)
- [WeData API: ListInstances](https://www-sg.tencentcloud.com/zh/document/product/1174/73817)
- [WeData API: DescribeInstanceLog (2021-08-20, older API)](https://intl.cloud.tencent.com/document/api/1174/60970)
- [WeData API: DescribeScheduleInstances](https://www-sg.tencentcloud.com/document/api/1174/61056)
