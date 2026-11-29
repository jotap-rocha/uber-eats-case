"""Task 07: o pipeline do ADF (definição estática, sem conta Azure).

A definição vive em azure/infra/warehouse/adf/pipeline_carga.json.tftpl (a MESMA que o Terraform renderiza).
Este teste a renderiza com valores de mentira e **simula a semântica de dependências do ADF** em cada cenário de
falha, para provar as promessas do PRD:
- sem lote novo, nenhuma chamada de resume;
- se o pool foi ligado, a pausa roda em qualquer desfecho (sucesso, falha ou skipped) e é confirmada (`Paused`);
- o pipeline termina FALHO quando qualquer etapa falha (no ADF só as atividades folha decidem o resultado, então
  uma falha seguida de pausa bem-sucedida seria mascarada sem as atividades `Fail` explícitas).
"""

from __future__ import annotations

import itertools
import json
import re
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
WAREHOUSE = REPO_ROOT / "azure" / "infra" / "warehouse"
TEMPLATE = WAREHOUSE / "adf" / "pipeline_carga.json.tftpl"
ADF_TF = WAREHOUSE / "adf.tf"

VALUES = {
    "storage_account": "stubereatswhdsv",
    "subscription_id": "SUBSCRIPTION_ID_PLACEHOLDER",
    "resource_group": "rg-ubereats-wh-dsv",
    "workspace": "syn-ubereats-wh-dsv",
    "pool": "dw",
    "linked_service": "ls_synapse_pool",
    "load_procedure": "ctl.sp_run_batch",
}
Activity = dict[str, Any]


def _render() -> str:
    text = TEMPLATE.read_text(encoding="utf-8")
    for key, value in VALUES.items():
        text = text.replace("${" + key + "}", value)
    assert "${" not in text, "placeholder sem valor no template"
    return text


def load_activities() -> list[Activity]:
    activities = json.loads(_render())
    assert isinstance(activities, list) and activities
    return activities


def flatten(activities: list[Activity]) -> list[Activity]:
    out: list[Activity] = []
    for activity in activities:
        out.append(activity)
        props = activity.get("typeProperties", {})
        for key in ("ifTrueActivities", "ifFalseActivities", "activities"):
            out.extend(flatten(props.get(key, [])))
    return out


# ------------------------------------------------------------------ simulador da semântica do ADF
def _satisfied(dependency: dict[str, Any], status: dict[str, str]) -> bool:
    conditions = set(dependency["dependencyConditions"])
    if "Completed" in conditions:
        conditions |= {"Succeeded", "Failed"}
    return status[dependency["activity"]] in conditions


def _leaves(activities: list[Activity]) -> list[Activity]:
    depended = {d["activity"] for a in activities for d in a.get("dependsOn", [])}
    return [a for a in activities if a["name"] not in depended]


def _rollup(activities: list[Activity], status: dict[str, str]) -> str:
    """Resultado de um grupo de atividades: falha se alguma FOLHA falhou (folha pulada não conta)."""
    return (
        "Failed" if any(status[a["name"]] == "Failed" for a in _leaves(activities)) else "Succeeded"
    )


def evaluate(activities: list[Activity], failing: set[str], new_batch: bool) -> dict[str, str]:
    status: dict[str, str] = {}
    pending = list(activities)
    while pending:
        progressed = False
        for activity in list(pending):
            deps = activity.get("dependsOn", [])
            if any(d["activity"] not in status for d in deps):
                continue
            pending.remove(activity)
            progressed = True
            if not all(_satisfied(d, status) for d in deps):
                status[activity["name"]] = "Skipped"
                continue
            if activity["type"] == "IfCondition":
                branch_key = "ifTrueActivities" if new_batch else "ifFalseActivities"
                branch = activity["typeProperties"].get(branch_key, [])
                inner = evaluate(branch, failing, new_batch)
                status.update(inner)
                status[activity["name"]] = _rollup(branch, inner) if branch else "Succeeded"
            elif activity["type"] == "Fail":
                status[activity["name"]] = "Failed"
            else:
                status[activity["name"]] = "Failed" if activity["name"] in failing else "Succeeded"
        assert progressed, "dependências cíclicas ou ausentes"
    return status


def pipeline_status(
    activities: list[Activity], failing: set[str], new_batch: bool = True
) -> tuple[str, dict[str, str]]:
    status = evaluate(activities, failing, new_batch)
    return _rollup(activities, status), status


REAL_STEPS = [
    "VerificarLoteNovo",
    "LigarPool",
    "AguardarOnline",
    "ExecutarCarga",
    "DesligarPool",
    "AguardarPausado",
]


def _scenarios() -> list[frozenset[str]]:
    singles = [frozenset({s}) for s in REAL_STEPS]
    pairs = [frozenset(p) for p in itertools.combinations(REAL_STEPS, 2)]
    return [frozenset(), *singles, *pairs]


# ------------------------------------------------------------------ ac1
def test_no_new_batch_skips_resume() -> None:
    acts = load_activities()
    result, status = pipeline_status(acts, failing=set(), new_batch=False)
    assert result == "Succeeded"
    for step in ("LigarPool", "AguardarOnline", "ExecutarCarga", "DesligarPool"):
        assert step not in status, f"{step} não pode rodar sem lote novo"


def test_resume_exists_only_once_and_only_inside_the_new_batch_branch() -> None:
    acts = load_activities()
    resumes = [
        a
        for a in flatten(acts)
        if "/resume?" in json.dumps(a.get("typeProperties", {}).get("url", ""))
    ]
    assert [a["name"] for a in resumes] == ["LigarPool"]
    top_level = {a["name"] for a in acts}
    assert "LigarPool" not in top_level, (
        "o resume só pode estar dentro do ramo de lote novo (IfCondition)"
    )
    gate = next(a for a in acts if a["type"] == "IfCondition")
    assert "LigarPool" in {a["name"] for a in gate["typeProperties"]["ifTrueActivities"]}
    assert not gate["typeProperties"].get("ifFalseActivities"), (
        "sem lote novo: nada a fazer, nem ligar o pool"
    )


def test_the_check_runs_before_the_resume_and_gates_it() -> None:
    acts = load_activities()
    gate = next(a for a in acts if a["type"] == "IfCondition")
    assert [d["activity"] for d in gate["dependsOn"]] == ["VerificarLoteNovo"]
    assert gate["dependsOn"][0]["dependencyConditions"] == ["Succeeded"]
    assert "VerificarLoteNovo" in gate["typeProperties"]["expression"]["value"]


def test_resume_never_runs_when_the_check_fails() -> None:
    _, status = pipeline_status(load_activities(), failing={"VerificarLoteNovo"})
    assert status["SeHaLoteNovo"] == "Skipped"
    assert "LigarPool" not in status or status["LigarPool"] == "Skipped"


# ------------------------------------------------------------------ ac2
@pytest.mark.parametrize("failing", _scenarios(), ids=lambda s: "+".join(sorted(s)) or "tudo-ok")
def test_pause_on_all_outcomes(failing: frozenset[str]) -> None:
    """Se o pool foi ligado (ou o resume foi tentado), a pausa roda e é confirmada, qualquer que seja o desfecho."""
    _, status = pipeline_status(load_activities(), set(failing))
    if "VerificarLoteNovo" in failing:
        assert status["SeHaLoteNovo"] == "Skipped" and "DesligarPool" not in status
        return
    assert status["LigarPool"] != "Skipped"
    assert status["DesligarPool"] != "Skipped", (
        "a pausa tem que rodar mesmo com falha/skipped antes dela"
    )
    if "DesligarPool" not in failing:
        assert status["DesligarPool"] == "Succeeded"
        assert status["AguardarPausado"] != "Skipped", "o estado Paused tem que ser confirmado"


def test_pause_runs_after_a_failed_resume_and_a_failed_load() -> None:
    for failed in ("LigarPool", "AguardarOnline", "ExecutarCarga"):
        _, status = pipeline_status(load_activities(), {failed})
        assert status["DesligarPool"] == "Succeeded", failed
        assert status["AguardarPausado"] == "Succeeded", failed


def test_pause_depends_on_the_load_with_every_outcome() -> None:
    pause = next(a for a in flatten(load_activities()) if a["name"] == "DesligarPool")
    (dependency,) = pause["dependsOn"]
    assert dependency["activity"] == "ExecutarCarga"
    assert set(dependency["dependencyConditions"]) == {"Succeeded", "Failed", "Skipped"}


def test_paused_state_is_confirmed_by_polling() -> None:
    acts = {a["name"]: a for a in flatten(load_activities())}
    until = acts["AguardarPausado"]
    assert until["type"] == "Until"
    assert "'Paused'" in until["typeProperties"]["expression"]["value"]
    assert [d["activity"] for d in until["dependsOn"]] == ["DesligarPool"]
    online = acts["AguardarOnline"]
    assert "'Online'" in online["typeProperties"]["expression"]["value"]
    for loop in (until, online):
        inner_types = {a["type"] for a in loop["typeProperties"]["activities"]}
        assert {"WebActivity", "Wait"} <= inner_types, (
            "o laço consulta o estado e espera entre as consultas"
        )


# ------------------------------------------------------------------ o pipeline não mascara falhas
@pytest.mark.parametrize("failing", _scenarios(), ids=lambda s: "+".join(sorted(s)) or "tudo-ok")
def test_pipeline_fails_when_any_step_fails_and_succeeds_otherwise(failing: frozenset[str]) -> None:
    result, status = pipeline_status(load_activities(), set(failing))
    expected = "Failed" if failing else "Succeeded"
    assert result == expected, f"{sorted(failing)} -> {result}: {status}"


# ------------------------------------------------------------------ ac3
def test_concurrency_and_trigger_off() -> None:
    text = ADF_TF.read_text(encoding="utf-8")
    pipeline = text.split('resource "azurerm_data_factory_pipeline"', 1)[1].split("\nresource ", 1)[
        0
    ]
    assert re.search(r"concurrency\s*=\s*1\b", pipeline), (
        "concorrência 1: a execução seguinte espera"
    )
    trigger = text.split('resource "azurerm_data_factory_trigger_schedule"', 1)[1].split(
        "\nresource ", 1
    )[0]
    assert re.search(r"activated\s*=\s*false", trigger), (
        "o gatilho diário é declarado e fica DESLIGADO"
    )
    assert re.search(r'frequency\s*=\s*"Day"', trigger)
    assert "E. South America Standard Time" in trigger, "fuso de Brasília, nome Windows"


# ------------------------------------------------------------------ ac4
def test_no_secrets() -> None:
    rendered = _render()
    for forbidden in (
        "password",
        "pwd=",
        "accountkey",
        "sharedaccesssignature",
        "sas",
        "client_secret",
        "bearer ",
    ):
        assert (
            forbidden not in rendered.lower()
            or forbidden == "sas"
            and "sas" not in re.sub(r"\b(\w*sas\w*)\b", "", rendered.lower())
        ), forbidden
    assert not re.search(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", rendered.lower()
    )
    tf = ADF_TF.read_text(encoding="utf-8")
    connection = re.search(r"connection_string\s*=\s*\"([^\"]+)\"", tf)
    assert connection, "serviço vinculado do Synapse sem connection_string"
    assert not re.search(r"(?i)password|pwd|user id|uid", connection.group(1)), (
        "sem credencial: identidade gerenciada"
    )


def test_every_web_activity_authenticates_with_the_managed_identity() -> None:
    webs = [a for a in flatten(load_activities()) if a["type"] == "WebActivity"]
    assert len(webs) >= 5
    for web in webs:
        auth = web["typeProperties"]["authentication"]
        assert auth["type"] == "MSI", web["name"]
        assert auth["resource"] in {"https://management.azure.com/", "https://storage.azure.com/"}
        assert "headers" not in web["typeProperties"] or "authorization" not in {
            k.lower() for k in web["typeProperties"]["headers"]
        }, "nenhum token manual em cabeçalho"


# ------------------------------------------------------------------ custo e estrutura
def test_every_loop_and_the_load_have_bounded_timeouts() -> None:
    acts = {a["name"]: a for a in flatten(load_activities())}

    def minutes(timeout: str) -> int:
        days, hms = timeout.split(".")
        h, m, s = (int(x) for x in hms.split(":"))
        return int(days) * 1440 + h * 60 + m + (1 if s else 0)

    assert minutes(acts["AguardarOnline"]["typeProperties"]["timeout"]) <= 30
    assert minutes(acts["AguardarPausado"]["typeProperties"]["timeout"]) <= 30
    assert minutes(acts["ExecutarCarga"]["policy"]["timeout"]) <= 120, (
        "a carga tem teto de tempo (custo por hora)"
    )
    for name in ("LigarPool", "VerificarLoteNovo"):
        assert acts[name]["policy"]["retry"] == 0, "sem retry automático em ligar e verificar"
    assert 1 <= acts["DesligarPool"]["policy"]["retry"] <= 3, (
        "pausar é idempotente: retry curto (resume em trânsito)"
    )
    assert acts["ExecutarCarga"]["policy"]["retry"] == 0, (
        "retry automático da carga dobraria o custo; o usuário redispara"
    )
    for name in ("ConsultarEstadoOnline", "ConsultarEstadoPausa"):
        assert 1 <= acts[name]["policy"]["retry"] <= 3, (
            "o GET de estado é só leitura: retry curto contra 429/503"
        )


def test_resource_ids_come_from_template_variables_not_literals() -> None:
    raw = TEMPLATE.read_text(encoding="utf-8")
    for key in ("subscription_id", "resource_group", "workspace", "pool", "storage_account"):
        assert "${" + key + "}" in raw
    assert "management.azure.com/subscriptions/${subscription_id}" in raw


def test_template_variables_match_what_terraform_passes() -> None:
    raw = TEMPLATE.read_text(encoding="utf-8")
    used = set(re.findall(r"\$\{(\w+)\}", raw))
    tf = ADF_TF.read_text(encoding="utf-8")
    block = tf.split("templatefile(", 1)[1].split("})", 1)[0]
    passed = set(re.findall(r"^\s*(\w+)\s*=", block, re.MULTILINE))
    assert used == set(VALUES) == passed, (used, passed)


def test_activity_names_are_unique_and_dependencies_resolve() -> None:
    flat = flatten(load_activities())
    names = [a["name"] for a in flat]
    assert len(names) == len(set(names))
    for activity in flat:
        for dep in activity.get("dependsOn", []):
            assert dep["activity"] in names, (activity["name"], dep)


def test_the_load_calls_the_orchestrating_procedure_with_the_batch_id() -> None:
    load = next(a for a in flatten(load_activities()) if a["name"] == "ExecutarCarga")
    props = load["typeProperties"]
    assert load["type"] == "SqlServerStoredProcedure"
    assert props["storedProcedureName"] == VALUES["load_procedure"]
    assert (
        props["storedProcedureParameters"]["batch_id"]["value"] == "@pipeline().parameters.batch_id"
    )
    assert load["linkedServiceName"]["referenceName"] == VALUES["linked_service"]


def test_the_batch_check_lists_the_landing_with_the_prefix_parameter() -> None:
    check = next(a for a in flatten(load_activities()) if a["name"] == "VerificarLoteNovo")
    url = check["typeProperties"]["url"]
    assert check["typeProperties"]["method"] == "GET"
    assert (
        "comp=list" in url
        and "maxresults=1" in url
        and "pipeline().parameters.landing_prefix" in url
    )
    assert VALUES["storage_account"] in url and "/landing?" in url


ADF_USER_SCRIPT = REPO_ROOT / "azure" / "sql" / "provisioning" / "adf_user.sql.template"


def test_adf_database_user_script_grants_only_execute_on_the_ctl_schema() -> None:
    """US 20: o ADF vira usuário do banco só para executar procedures do `ctl` (nada de leitura/escrita direta)."""
    text = ADF_USER_SCRIPT.read_text(encoding="utf-8")
    assert "CREATE USER [$(adf_name)] FROM EXTERNAL PROVIDER" in text
    assert "GRANT EXECUTE ON SCHEMA::ctl TO [$(adf_name)]" in text
    for forbidden in (
        "db_owner",
        "db_datareader",
        "db_datawriter",
        "db_ddladmin",
        "CONTROL",
        "SELECT ON",
        "ALTER",
    ):
        assert forbidden.lower() not in text.lower().replace("-- ", ""), forbidden
    assert "IF NOT EXISTS" in text, "idempotente: não recria o usuário"


def test_adf_user_script_stays_outside_the_numbered_series_that_runs_locally() -> None:
    """`FROM EXTERNAL PROVIDER` só existe no Synapse: se fosse NNN_*.sql, quebraria o gate pesado local."""
    from warehouse_tools.sql_lint import NUMBERED_SCRIPT

    assert not NUMBERED_SCRIPT.match(ADF_USER_SCRIPT.name)
    assert ADF_USER_SCRIPT.parent.name == "provisioning"


def test_an_empty_landing_prefix_never_turns_the_pool_on() -> None:
    """Sem prefixo, a verificação listaria a landing inteira e ligaria o pool por qualquer arquivo."""
    gate = next(a for a in load_activities() if a["type"] == "IfCondition")
    expression = gate["typeProperties"]["expression"]["value"]
    assert "greater(length(pipeline().parameters.landing_prefix), 0)" in expression
    assert "'<Blob>'" in expression


def test_the_daily_trigger_does_not_pass_an_empty_prefix() -> None:
    tf = ADF_TF.read_text(encoding="utf-8")
    trigger = tf.split('resource "azurerm_data_factory_trigger_schedule"', 1)[1].split(
        "\nresource ", 1
    )[0]
    assert re.search(r"landing_prefix\s*=\s*\"@formatDateTime\(trigger\(\)\.scheduledTime", trigger)


def test_a_failed_load_with_a_failed_pause_reports_the_pause_failure() -> None:
    """Par ExecutarCarga + DesligarPool: a pausa falhou, então AguardarPausado e FalhaCarga ficam pulados."""
    result, status = pipeline_status(load_activities(), {"ExecutarCarga", "DesligarPool"})
    assert result == "Failed"
    assert status["FalhaPausa"] == "Failed"
    assert status["AguardarPausado"] == "Skipped" and status["FalhaCarga"] == "Skipped"


def test_documented_limits_of_the_static_simulation() -> None:
    """O simulador NÃO modela timeout de Until, status Cancelled nem Until dentro de IfCondition (a validar na task 21)."""
    doc = (REPO_ROOT / "azure" / "docs" / "ADF_PIPELINE_CARGA.md").read_text(encoding="utf-8")
    for limit in ("Cancelled", "Until", "task 21", "lote novo"):
        assert limit in doc, limit
