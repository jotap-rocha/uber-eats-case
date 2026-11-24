"""Task 12 / ac1: a soma da `stg` pelo estado final por PK é igual à da origem congelada; qualquer diferença falha.

Falha = os arquivos do lote vão para `falhou` (nunca `aplicado`) e a procedure faz THROW. A "origem congelada" é o
valor que o orquestrador registra com `ctl.sp_register_source_sum`. Só valores sentinela; gate pesado (`-m sqlserver`).
"""

from __future__ import annotations

import random
from decimal import Decimal

import pymssql
import pytest
from stg_support import (
    PG_CITIES,
    PG_PRODUCTS,
    apply_batch,
    dump,
    load,
    new_batch,
    pg_city,
    pg_product,
    scalar,
    status,
)

pytestmark = pytest.mark.sqlserver

_WIPE = (
    "stg.event",
    "stg.rejected",
    "stg.raw_line",
    "ctl.load_file",
    "ctl.load_file_log",
    "ctl.source_sum",
    "dw.event_ledger",
)


@pytest.fixture(autouse=True)
def _estado_limpo(ctl_conn: pymssql.Connection) -> None:
    """A conferência soma a tabela inteira (todos os lotes): cada teste começa com o banco do módulo vazio."""
    cur = ctl_conn.cursor()
    for table in _WIPE:
        cur.execute(f"DELETE FROM {table}")


def _pk() -> int:
    return random.randint(10_000_000, 900_000_000)


def _register(conn: pymssql.Connection, batch: str, table: str, amount: str) -> None:
    conn.cursor().execute("EXEC ctl.sp_register_source_sum %s, %s, %s", (batch, table, amount))


def _reconcile(conn: pymssql.Connection, batch: str) -> None:
    conn.cursor().execute("EXEC dw.sp_reconcile_batch %s", (batch,))


def _delete(pk: int, lsn: int) -> str:
    rec = pg_product(pk, "1.00", lsn=lsn)
    data = rec["_airbyte_data"]
    for col in list(data):
        if col not in {"product_id", "_ab_cdc_updated_at", "_ab_cdc_lsn"}:
            data[col] = None
    data["_ab_cdc_deleted_at"] = "2026-11-21T16:00:00Z"
    return dump(rec)


def test_soma_igual_passa_e_nao_marca_nada(ctl_conn: pymssql.Connection) -> None:
    batch = new_batch()
    load(
        ctl_conn,
        batch,
        PG_PRODUCTS,
        [dump(pg_product(_pk(), "10.10")), dump(pg_product(_pk(), "5.55"))],
    )
    _register(ctl_conn, batch, PG_PRODUCTS, "15.65")

    _reconcile(ctl_conn, batch)

    assert status(ctl_conn, batch, PG_PRODUCTS)["state"] == "carregado"


def test_diferenca_de_um_centavo_falha_sem_marcar_o_ctl(ctl_conn: pymssql.Connection) -> None:
    batch = new_batch()
    load(
        ctl_conn,
        batch,
        PG_PRODUCTS,
        [dump(pg_product(_pk(), "10.10")), dump(pg_product(_pk(), "5.55"))],
    )
    _register(ctl_conn, batch, PG_PRODUCTS, "15.66")  # origem 1 centavo acima

    with pytest.raises(pymssql.Error, match="diverge"):
        _reconcile(ctl_conn, batch)

    result = status(ctl_conn, batch, PG_PRODUCTS)
    assert result["state"] == "falhou"
    assert "15.65" in result["error_message"] and "15.66" in result["error_message"]
    with pytest.raises(pymssql.Error, match="lote incompleto"):
        apply_batch(ctl_conn, batch)
    assert scalar(ctl_conn, "SELECT COUNT(*) FROM dw.event_ledger WHERE batch_id = %s", batch) == 0


def test_so_a_ultima_versao_de_cada_pk_conta_e_delete_sai(ctl_conn: pymssql.Connection) -> None:
    """Preço mudou duas vezes e uma linha foi apagada: a soma é só das últimas versões vivas."""
    a, b, c = _pk(), _pk(), _pk()
    batch = new_batch()
    load(
        ctl_conn,
        batch,
        PG_PRODUCTS,
        [
            dump(pg_product(a, "10.00", lsn=1)),
            dump(pg_product(a, "12.00", lsn=2)),  # a vale 12,00
            dump(pg_product(b, "7.00", lsn=3)),
            dump(pg_product(c, "100.00", lsn=4)),
            _delete(c, 5),  # c foi apagado
        ],
    )
    _register(ctl_conn, batch, PG_PRODUCTS, "19.00")  # 12,00 + 7,00

    _reconcile(ctl_conn, batch)

    assert status(ctl_conn, batch, PG_PRODUCTS)["state"] == "carregado"


def test_delete_com_a_linha_completa_tambem_sai_da_soma(ctl_conn: pymssql.Connection) -> None:
    """Com REPLICA IDENTITY FULL o delete traz o preço antigo: ele não pode somar (a linha não existe mais)."""
    a, b = _pk(), _pk()
    apagado = pg_product(a, "100.00", lsn=2)
    apagado["_airbyte_data"]["_ab_cdc_deleted_at"] = "2026-11-21T16:00:00Z"
    batch = new_batch()
    load(
        ctl_conn,
        batch,
        PG_PRODUCTS,
        [dump(pg_product(a, "100.00", lsn=1)), dump(apagado), dump(pg_product(b, "3.00", lsn=3))],
    )
    _register(ctl_conn, batch, PG_PRODUCTS, "3.00")

    _reconcile(ctl_conn, batch)

    assert status(ctl_conn, batch, PG_PRODUCTS)["state"] == "carregado"


def test_estado_final_entre_lotes_diferentes(ctl_conn: pymssql.Connection) -> None:
    """O sync incremental traz só mudanças; a origem é a tabela inteira. A conferência junta os lotes."""
    a, b = _pk(), _pk()
    um, dois = new_batch(), new_batch()
    load(
        ctl_conn,
        um,
        PG_PRODUCTS,
        [dump(pg_product(a, "10.00", lsn=1)), dump(pg_product(b, "20.00", lsn=2))],
        file="prova/products/um.jsonl.gz",
    )
    _register(ctl_conn, um, PG_PRODUCTS, "30.00")
    _reconcile(ctl_conn, um)
    apply_batch(ctl_conn, um)

    load(
        ctl_conn,
        dois,
        PG_PRODUCTS,
        [dump(pg_product(b, "25.00", lsn=3)), _delete(a, 4)],
        file="prova/products/dois.jsonl.gz",
    )
    _register(ctl_conn, dois, PG_PRODUCTS, "25.00")  # a apagado, b a 25,00

    _reconcile(ctl_conn, dois)

    assert (
        status(ctl_conn, dois, PG_PRODUCTS, "prova/products/dois.jsonl.gz")["state"] == "carregado"
    )


def test_soma_exata_em_centavos_sem_float(ctl_conn: pymssql.Connection) -> None:
    """0,10 + 0,20 fecha em 0,30 exatos (em FLOAT daria 0,30000000000000004)."""
    batch = new_batch()
    load(
        ctl_conn,
        batch,
        PG_PRODUCTS,
        [dump(pg_product(_pk(), "0.10")), dump(pg_product(_pk(), "0.20"))],
    )
    _register(ctl_conn, batch, PG_PRODUCTS, "0.30")

    _reconcile(ctl_conn, batch)

    assert status(ctl_conn, batch, PG_PRODUCTS)["state"] == "carregado"


def test_tabela_monetaria_sem_soma_da_origem_nao_pula_a_conferencia(
    ctl_conn: pymssql.Connection,
) -> None:
    batch = new_batch()
    load(ctl_conn, batch, PG_PRODUCTS, [dump(pg_product(_pk(), "10.00"))])

    with pytest.raises(pymssql.Error, match="sem soma da origem"):
        _reconcile(ctl_conn, batch)


def test_tabela_sem_coluna_monetaria_nao_entra_na_conferencia(ctl_conn: pymssql.Connection) -> None:
    batch = new_batch()
    load(ctl_conn, batch, PG_CITIES, [dump(pg_city(_pk()))])

    _reconcile(ctl_conn, batch)  # não exige soma e não falha

    assert status(ctl_conn, batch, PG_CITIES)["state"] == "carregado"


def test_registrar_a_soma_de_novo_atualiza_sem_duplicar(ctl_conn: pymssql.Connection) -> None:
    batch = new_batch()
    _register(ctl_conn, batch, PG_PRODUCTS, "1.00")
    _register(ctl_conn, batch, PG_PRODUCTS, "2.00")

    rows = scalar(ctl_conn, "SELECT COUNT(*) FROM ctl.source_sum WHERE batch_id = %s", batch)
    value = scalar(ctl_conn, "SELECT amount_sum FROM ctl.source_sum WHERE batch_id = %s", batch)
    assert rows == 1
    assert value == Decimal("2.00")


def test_depois_de_corrigir_a_origem_a_reexecucao_confere_de_novo(
    ctl_conn: pymssql.Connection,
) -> None:
    pk = _pk()
    batch = new_batch()
    load(ctl_conn, batch, PG_PRODUCTS, [dump(pg_product(pk, "10.00"))])
    _register(ctl_conn, batch, PG_PRODUCTS, "11.00")
    with pytest.raises(pymssql.Error, match="diverge"):
        _reconcile(ctl_conn, batch)

    _register(ctl_conn, batch, PG_PRODUCTS, "10.00")  # a origem foi relida e bate
    assert (
        load(ctl_conn, batch, PG_PRODUCTS, [dump(pg_product(pk, "10.00"))])["state"] == "carregado"
    )
    _reconcile(ctl_conn, batch)
    apply_batch(ctl_conn, batch)

    assert status(ctl_conn, batch, PG_PRODUCTS)["state"] == "aplicado"


def test_eventos_de_arquivo_que_falhou_nao_entram_na_soma(ctl_conn: pymssql.Connection) -> None:
    """Só arquivos `carregado`/`aplicado` contam: o resíduo de um arquivo `falhou` não pode inflar a soma."""
    batch = new_batch()
    load(
        ctl_conn,
        batch,
        PG_PRODUCTS,
        [dump(pg_product(_pk(), "10.00"))],
        file="prova/products/ok.jsonl.gz",
    )
    ruim = "prova/products/falhou.jsonl.gz"
    cur = ctl_conn.cursor()
    cur.execute("EXEC ctl.sp_discover_file %s, %s, %s", (batch, PG_PRODUCTS, ruim))
    cur.execute(
        "EXEC ctl.sp_set_state %s, %s, %s, 'falhou', @error_message = 'sentinela'",
        (batch, PG_PRODUCTS, ruim),
    )
    cur.execute(
        "INSERT INTO stg.event (batch_id, table_name, file_name, cdc_source_system, cdc_operation, cdc_commit_ts, "
        "cdc_sequence, pk_value, payload, loaded_at) VALUES (%s, %s, %s, 'postgres-ubereats', 'u', "
        "SYSUTCDATETIME(), 99, '999', '{\"price\": 999.00}', SYSUTCDATETIME())",
        (batch, PG_PRODUCTS, ruim),
    )
    _register(ctl_conn, batch, PG_PRODUCTS, "10.00")

    _reconcile(ctl_conn, batch)

    assert (
        status(ctl_conn, batch, PG_PRODUCTS, "prova/products/ok.jsonl.gz")["state"] == "carregado"
    )
