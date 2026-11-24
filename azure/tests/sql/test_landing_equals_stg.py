"""Task 10 / ac4: por tabela, landing = `stg` + rejeitadas; arquivo ilegível ou erro de carga falha sem marcar o `ctl`."""

from __future__ import annotations

from decimal import Decimal

import pymssql
import pytest
from stg_support import (
    FILE,
    ORA_CITIES,
    PG_CITIES,
    PG_PRODUCTS,
    count_events,
    count_rejected,
    dump,
    load,
    new_batch,
    ora_city,
    pg_city,
    pg_product,
    status,
)

pytestmark = pytest.mark.sqlserver

BROKEN = "isto nao e json"


@pytest.mark.parametrize(
    ("table", "maker"),
    [
        (PG_CITIES, lambda i: pg_city(i, lsn=16790000000 + i)),
        (ORA_CITIES, lambda i: ora_city(i)),
    ],
)
def test_landing_igual_a_stg_mais_rejeitadas(
    ctl_conn: pymssql.Connection, table: str, maker: object
) -> None:
    batch = new_batch()
    good = [dump(maker(i)) for i in range(1, 200)]  # type: ignore[operator]
    lines = [*good, BROKEN]  # 200 linhas no arquivo
    result = load(ctl_conn, batch, table, lines)

    assert result["state"] == "carregado"
    assert len(lines) == count_events(ctl_conn, batch) + count_rejected(ctl_conn, batch)
    assert result["rows_loaded"] + result["rows_rejected"] == len(lines)


def test_linha_em_branco_no_fim_do_arquivo_nao_conta_como_registro(
    ctl_conn: pymssql.Connection,
) -> None:
    batch = new_batch()
    result = load(ctl_conn, batch, PG_CITIES, [dump(pg_city(1)), "", "   "])

    assert result["state"] == "carregado"
    assert (result["rows_loaded"], result["rows_rejected"]) == (1, 0)


def test_arquivo_vazio_carrega_com_zero_linhas(ctl_conn: pymssql.Connection) -> None:
    batch = new_batch()
    result = load(ctl_conn, batch, PG_CITIES, [])

    assert result["state"] == "carregado"
    assert (result["rows_loaded"], result["rows_rejected"]) == (0, 0)


def test_tabela_sem_contrato_falha_sem_marcar_o_ctl(ctl_conn: pymssql.Connection) -> None:
    batch = new_batch()
    result = load(ctl_conn, batch, "postgres-ubereats.tabela_inexistente", [dump(pg_city(1))])

    assert result["state"] == "falhou"
    assert "contrato" in result["error_message"]
    assert count_events(ctl_conn, batch) == 0


def test_arquivo_nao_descoberto_no_ctl_e_recusado(ctl_conn: pymssql.Connection) -> None:
    with pytest.raises(pymssql.Error, match="nao descoberto"):
        ctl_conn.cursor().execute(
            "EXEC stg.sp_load_file %s, %s, %s", (new_batch(), PG_CITIES, FILE)
        )


def test_so_texto_ilegivel_no_arquivo_falha_acima_do_limite(ctl_conn: pymssql.Connection) -> None:
    """Arquivo que não é JSONL (tudo ilegível) passa de 1% e falha."""
    batch = new_batch()
    result = load(ctl_conn, batch, PG_CITIES, [BROKEN] * 10)

    assert result["state"] == "falhou"
    assert status(ctl_conn, batch, PG_CITIES)["rows_loaded"] is None
    assert count_events(ctl_conn, batch) == 0


def test_soma_de_controle_do_valor_monetario_e_exata_em_centavos(
    ctl_conn: pymssql.Connection,
) -> None:
    """O preço chega como número JSON; a soma não passa por FLOAT (0.1 + 0.2 fecha em 0.30)."""
    batch = new_batch()
    lines = [dump(pg_product(1, "0.10")), dump(pg_product(2, "0.20")), dump(pg_product(3, "12.34"))]
    result = load(ctl_conn, batch, PG_PRODUCTS, lines)

    assert result["state"] == "carregado"
    assert result["amount_sum"] == Decimal("12.64")
