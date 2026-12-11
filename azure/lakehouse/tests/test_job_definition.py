"""Teste da Task 17 (ac1): definição do Job `lakehouse_run` no bundle."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
BUNDLE_PATH = REPO_ROOT / "azure" / "lakehouse" / "databricks.yml"


def test_job_has_two_tasks_timeout_and_schedule_off() -> None:
    """ac1: Job tem 2 tarefas (pipeline -> conferencias), concorrência 1, timeout > 0 e schedule PAUSED."""
    data: dict[str, Any] = yaml.safe_load(BUNDLE_PATH.read_text(encoding="utf-8"))
    job = data["resources"]["jobs"]["lakehouse_run"]

    assert job.get("max_concurrent_runs") == 1, "max_concurrent_runs deve ser 1"
    timeout = job.get("timeout_seconds")
    assert isinstance(timeout, int) and timeout > 0, "timeout_seconds deve ser inteiro positivo"

    schedule = job.get("schedule")
    assert isinstance(schedule, dict) and schedule.get("pause_status") == "PAUSED", (
        "agendamento do Job deve estar explicitamente desligado (`pause_status: PAUSED`)"
    )

    tasks = job.get("tasks")
    assert isinstance(tasks, list) and len(tasks) == 2, f"esperado 2 tarefas, obtido {len(tasks or [])}"

    by_key = {t["task_key"]: t for t in tasks}
    assert "pipeline_lakeflow" in by_key and "conferencias" in by_key
    assert "pipeline_task" in by_key["pipeline_lakeflow"]
    assert "sql_task" in by_key["conferencias"]

    deps = [d["task_key"] for d in by_key["conferencias"].get("depends_on", [])]
    assert deps == ["pipeline_lakeflow"], "tarefa `conferencias` deve depender de `pipeline_lakeflow`"
