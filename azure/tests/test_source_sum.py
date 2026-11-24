"""Task 12 / ac2: o utilitário que lê a origem devolve só agregados, com o simulador desligado.

Tudo com runner falso: nenhum banco é consultado. Valores sentinela; nenhuma linha crua é usada.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from warehouse_tools import source_sum as ss

PRODUTOS = ss.SumSpec("postgres-ubereats.products", "postgres", "products", "price")
MOTORISTAS = ss.SumSpec("oracle-ubereats.PAYMENTS_FAKE", "oracle", "PAYMENTS_FAKE", "AMOUNT")
LIMPO = "python -m outro_processo\n"
DOCKER_OK = "postgres-ubereats postgres:16\noracle-ubereats gvenzl/oracle-free\n"


class FakeRunner:
    def __init__(self, replies: dict[str, str]) -> None:
        self.replies = replies
        self.calls: list[tuple[list[str], str]] = []

    def __call__(self, command: list[str], stdin: str) -> str:
        self.calls.append((command, stdin))
        return self.replies["oracle" if "oracle-ubereats" in command else "postgres"]


def _collect(runner: FakeRunner, specs: list[ss.SumSpec], **kw: object) -> dict[str, Decimal]:
    args: dict[str, object] = {"host_processes": LIMPO, "docker_ps": DOCKER_OK}
    args.update(kw)
    return ss.collect_sums(specs, runner=runner, **args)  # type: ignore[arg-type]


def test_returns_aggregates_only() -> None:
    """Devolve só um Decimal por tabela, exato em centavos (0,1 + 0,2 não passa por float)."""
    runner = FakeRunner(
        {"postgres": "t0|12345.67\n", "oracle": "Connected.\nTransaction set.\nt1|.30\n"}
    )
    sums = _collect(runner, [PRODUTOS, MOTORISTAS])

    assert sums == {
        "postgres-ubereats.products": Decimal("12345.67"),
        "oracle-ubereats.PAYMENTS_FAKE": Decimal("0.30"),
    }
    assert all(isinstance(v, Decimal) for v in sums.values())


def test_recusa_rodar_com_o_simulador_ligado() -> None:
    runner = FakeRunner({"postgres": "t0|1\n", "oracle": ""})
    with pytest.raises(RuntimeError, match="simulador está ligado"):
        _collect(runner, [PRODUTOS], host_processes="python -m simulator run\n")
    assert runner.calls == []  # nem chegou a consultar


def test_recusa_rodar_com_gerador_em_container() -> None:
    runner = FakeRunner({"postgres": "t0|1\n", "oracle": ""})
    with pytest.raises(RuntimeError, match="gerador"):
        _collect(runner, [PRODUTOS], docker_ps=DOCKER_OK + "gen-unified shadowtraffic\n")
    assert runner.calls == []


def test_recusa_rodar_se_nao_da_para_verificar_o_simulador() -> None:
    runner = FakeRunner({"postgres": "t0|1\n", "oracle": ""})
    with pytest.raises(RuntimeError, match="não verificado"):
        _collect(runner, [PRODUTOS], host_processes=None)


def test_so_emite_consulta_de_leitura_com_identificadores_validados() -> None:
    runner = FakeRunner({"postgres": "t0|1\n", "oracle": "t1|2\n"})
    _collect(runner, [PRODUTOS, MOTORISTAS])

    pg, oracle = runner.calls
    assert "default_transaction_read_only=on" in " ".join(pg[0])
    assert "SET TRANSACTION READ ONLY" in oracle[1]
    for _, sql in runner.calls:
        palavras = sql.upper()
        assert "UPDATE" not in palavras and "DELETE" not in palavras and "INSERT" not in palavras
        assert "SUM(" in palavras and "SELECT *" not in palavras


@pytest.mark.parametrize("ruim", ["price; DROP TABLE x", "pri ce", "1price", "a.b", "price--"])
def test_identificador_fora_da_lista_e_recusado(ruim: str) -> None:
    runner = FakeRunner({"postgres": "t0|1\n", "oracle": ""})
    spec = ss.SumSpec("postgres-ubereats.products", "postgres", "products", ruim)
    with pytest.raises(ValueError, match="identificadores"):
        _collect(runner, [spec])
    assert runner.calls == []


def test_linha_fora_do_formato_falha_sem_repetir_o_conteudo() -> None:
    cru = "REGISTRO-CRU-SENTINELA|joao@exemplo.invalid"
    runner = FakeRunner({"postgres": f"{cru}\n", "oracle": ""})
    with pytest.raises(RuntimeError) as erro:
        _collect(runner, [PRODUTOS])
    assert "SENTINELA" not in str(erro.value) and "exemplo.invalid" not in str(erro.value)


def test_erro_do_banco_so_mostra_o_codigo() -> None:
    runner = FakeRunner(
        {"postgres": "", "oracle": "ORA-00942: tabela ou visao inexistente SEGREDO\n"}
    )
    with pytest.raises(RuntimeError, match="ORA-00942") as erro:
        _collect(runner, [MOTORISTAS])
    assert "SEGREDO" not in str(erro.value)


def test_tabela_sem_resposta_falha_em_vez_de_assumir_zero() -> None:
    runner = FakeRunner({"postgres": "", "oracle": ""})
    with pytest.raises(RuntimeError, match="não devolveu"):
        _collect(runner, [PRODUTOS])


def test_tabela_repetida_e_recusada() -> None:
    runner = FakeRunner({"postgres": "t0|1\n", "oracle": ""})
    with pytest.raises(ValueError, match="repetida"):
        _collect(runner, [PRODUTOS, PRODUTOS])
