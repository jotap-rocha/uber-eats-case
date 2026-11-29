"""Task 15: `ctl.sp_run_batch` é o único caminho do lote até o `dw`, sem pular a conferência (parecer R1 do revisor).

Ordem: (copy -> load) -> reconciliação -> ledger -> modelo -> `aplicado`. Gate pesado (`pytest -m sqlserver`).
O COPY INTO só roda no Synapse: aqui os arquivos entram já `carregado` e a cadeia segue dali.
"""

from __future__ import annotations

from decimal import Decimal

import pymssql
import pytest
from dw_support import Scenario, estado_limpo, scalar, world  # noqa: F401

pytestmark = [pytest.mark.sqlserver, pytest.mark.usefixtures("estado_limpo")]


def _estados(conn: pymssql.Connection, batch: str) -> set[str]:
    cur = conn.cursor()
    cur.execute("SELECT state FROM ctl.load_file WHERE batch_id = %s", (batch,))
    return {r[0] for r in cur.fetchall()}


def _ledger(conn: pymssql.Connection) -> int:
    return int(scalar(conn, "SELECT COUNT(*) FROM dw.event_ledger"))


def test_lote_completo_chega_ao_dw_e_fecha_no_ctl(ctl_conn: pymssql.Connection) -> None:
    s = Scenario(ctl_conn)
    world(s)
    s.load_and_run()

    assert _estados(ctl_conn, s.batch) == {"aplicado"}
    assert scalar(ctl_conn, "SELECT COUNT(*) FROM dw.fact_payment") == 1
    assert scalar(ctl_conn, "SELECT SUM(amount) FROM dw.fact_tip") == Decimal("3.00")


def test_soma_divergente_nao_chega_ao_dw_nem_ao_ledger(ctl_conn: pymssql.Connection) -> None:
    s = Scenario(ctl_conn)
    world(s)
    somas = s.expected_sums()  # antes do load, que esvazia os eventos acumulados
    s.load(register_sums=False)
    for table, total in somas.items():
        errado = (
            total + Decimal("0.01") if table == "payments" else total
        )  # 1 centavo a mais na origem
        ctl_conn.cursor().execute(
            "EXEC ctl.sp_register_source_sum %s, %s, %s",
            (s.batch, f"postgres-ubereats.{table}", str(errado)),
        )

    with pytest.raises(pymssql.Error, match="diverge"):
        s.run()

    assert _ledger(ctl_conn) == 0  # a conferência vem ANTES do ledger
    assert scalar(ctl_conn, "SELECT COUNT(*) FROM dw.fact_payment") == 0
    assert "aplicado" not in _estados(ctl_conn, s.batch)


def test_tabela_monetaria_sem_soma_da_origem_nao_e_aplicada(ctl_conn: pymssql.Connection) -> None:
    s = Scenario(ctl_conn)
    world(s)
    s.load(register_sums=False)

    with pytest.raises(pymssql.Error, match="sem soma da origem"):
        s.run()

    assert _ledger(ctl_conn) == 0
    assert "aplicado" not in _estados(ctl_conn, s.batch)


def test_reexecutar_o_lote_nao_muda_o_estado(ctl_conn: pymssql.Connection) -> None:
    s = Scenario(ctl_conn)
    world(s)
    s.load_and_run()
    ledger, pagamentos = _ledger(ctl_conn), scalar(ctl_conn, "SELECT COUNT(*) FROM dw.fact_payment")

    s.run()

    assert (_ledger(ctl_conn), scalar(ctl_conn, "SELECT COUNT(*) FROM dw.fact_payment")) == (
        ledger,
        pagamentos,
    )
    assert _estados(ctl_conn, s.batch) == {"aplicado"}


def test_arquivo_pendente_sem_url_da_landing_falha_com_mensagem_clara(
    ctl_conn: pymssql.Connection,
) -> None:
    s = Scenario(ctl_conn)
    world(s)
    s.load()
    ctl_conn.cursor().execute(
        "EXEC ctl.sp_discover_file %s, %s, %s",
        (s.batch, "postgres-ubereats.cities", "prova/cities/pendente.jsonl.gz"),
    )

    with pytest.raises(pymssql.Error, match="landing_base_url"):
        s.run()

    assert _ledger(ctl_conn) == 0
