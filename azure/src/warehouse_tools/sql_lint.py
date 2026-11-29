"""Lint T-SQL para o Synapse Dedicated SQL Pool.

Responde: "este script usa algo que o Dedicated não aceita ou que o projeto proíbe?". Roda sem conta Azure.
Usa o tokenizador T-SQL do `sqlglot`: comentários, literais de texto e identificadores entre colchetes
não geram achado.

Erros: `trigger` e `scalar-udf` (proibidos pelo projeto), `openrowset`, `merge-output` e
`merge-values-source` (não suportados no Dedicated) e `tokenize` (script que o tokenizador não lê).
Avisos: `merge-dedicated-restrictions` (as restrições do `MERGE` só se confirmam no teste do Synapse, D19)
e `dynamic-sql`.

Limite conhecido: SQL dinâmico dentro de literal (`EXEC('CREATE TRIGGER ...')`) **não é analisado**; o lint
só avisa que existe. Scripts com SQL dinâmico precisam de revisão humana.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import sqlglot
from sqlglot.errors import TokenError
from sqlglot.tokens import Token, TokenType

NUMBERED_SCRIPT = re.compile(r"^\d{3}_.+\.sql$")
_LOOKAHEAD_RETURNS = 600
_LOOKAHEAD_TABLE = 4
_STRING_TYPES = {TokenType.STRING, TokenType.NATIONAL_STRING}
_STR, _ID = "<STR>", "<ID>"

Words = list[tuple[str, int]]


@dataclass(frozen=True)
class Finding:
    """Uma construção proibida ou suspeita, com a linha do script."""

    rule: str
    severity: str
    message: str
    line: int


def _words(sql: str) -> Words:
    """Tokens em maiúsculas, com a linha de cada um; literais e identificadores viram marcadores."""
    tokens: list[Token] = sqlglot.tokenize(sql, read="tsql")
    words: Words = []
    for token in tokens:
        if token.token_type in _STRING_TYPES:
            words.append((_STR, token.line))
        elif token.token_type == TokenType.IDENTIFIER:
            words.append((_ID, token.line))
        else:
            words.append((token.text.upper(), token.line))
    return words


def _is_scalar_function(words: Words, start: int) -> bool:
    """Função é escalar se o `RETURNS` não for seguido de `TABLE` (inline) nem de `@v TABLE` (multi-statement)."""
    end = min(len(words), start + _LOOKAHEAD_RETURNS)
    for j in range(start, end):
        if words[j][0] == "RETURNS":
            window = [w for w, _ in words[j + 1 : j + 1 + _LOOKAHEAD_TABLE]]
            if "AS" in window:
                window = window[: window.index("AS")]
            return "TABLE" not in window
    return False


def _merge_span(words: Words, start: int) -> Words:
    for end in range(start, len(words)):
        if words[end][0] == ";":
            return words[start : end + 1]
    return words[start:]


def _lint_ddl(words: Words, i: int, line: int) -> list[Finding]:
    """`CREATE`/`ALTER` seguido de TRIGGER ou FUNCTION escalar (aceita `CREATE OR ALTER`)."""
    if words[i][0] == "ALTER" and i > 0 and words[i - 1][0] == "OR":
        return []  # já tratado a partir do CREATE
    j = i + 1
    if j + 1 < len(words) and words[j][0] == "OR" and words[j + 1][0] == "ALTER":
        j += 2
    kind = words[j][0] if j < len(words) else ""
    if kind == "TRIGGER":
        return [
            Finding("trigger", "error", "Trigger é proibido no Warehouse (regra do projeto)", line)
        ]
    if kind == "FUNCTION" and _is_scalar_function(words, j):
        return [
            Finding(
                "scalar-udf",
                "error",
                "UDF escalar é proibida no Warehouse (regra do projeto)",
                line,
            )
        ]
    return []


def _lint_merge(words: Words, i: int, line: int) -> list[Finding]:
    span = _merge_span(words, i)
    texts = [w for w, _ in span]
    findings: list[Finding] = []
    if "OUTPUT" in texts:
        findings.append(
            Finding("merge-output", "error", "MERGE com OUTPUT não é suportado no Dedicated", line)
        )
    for k in range(len(texts) - 2):
        if texts[k] == "USING" and texts[k + 1] == "(" and texts[k + 2] == "VALUES":
            findings.append(
                Finding(
                    "merge-values-source",
                    "error",
                    "VALUES como fonte do USING não é suportado: use SELECT ... UNION ALL",
                    span[k][1],
                )
            )
    findings.append(
        Finding(
            "merge-dedicated-restrictions",
            "warning",
            "MERGE no Dedicated tem restrições (coluna de distribuição, IDENTITY): confirmar no teste do Synapse (D19)",
            line,
        )
    )
    return findings


def _is_dynamic_sql(words: Words, i: int) -> bool:
    word = words[i][0]
    window = [w for w, _ in words[i + 1 : i + 3]]
    if word in {"EXEC", "EXECUTE"}:
        return window[:1] == ["("]  # EXEC (<literal ou @variável>) executa texto, não procedure
    return word == "SP_EXECUTESQL" and window[:1] == [_STR]


def lint_tsql(sql: str) -> list[Finding]:
    try:
        words = _words(sql)
    except TokenError as exc:
        return [
            Finding("tokenize", "error", f"o script não pôde ser lido pelo tokenizador: {exc}", 1)
        ]
    findings: list[Finding] = []
    for i, (word, line) in enumerate(words):
        if word in {"CREATE", "ALTER"}:
            findings.extend(_lint_ddl(words, i, line))
        elif word == "OPENROWSET":
            findings.append(
                Finding(
                    "openrowset", "error", "OPENROWSET não é suportado no Dedicated SQL pool", line
                )
            )
        elif word == "MERGE":
            findings.extend(_lint_merge(words, i, line))
        elif _is_dynamic_sql(words, i):
            findings.append(
                Finding(
                    "dynamic-sql",
                    "warning",
                    "SQL dinâmico em literal não é analisado pelo lint: revisar à mão",
                    line,
                )
            )
    return findings


def has_errors(findings: list[Finding]) -> bool:
    return any(f.severity == "error" for f in findings)


def lint_file(path: Path) -> list[Finding]:
    return lint_tsql(path.read_text(encoding="utf-8"))


def lint_numbered_scripts(sql_dir: Path) -> dict[Path, list[Finding]]:
    """Só os scripts `NNN_nome.sql` entram; os legados sem número são referência e ficam de fora."""
    if not sql_dir.is_dir():
        return {}
    return {p: lint_file(p) for p in sorted(sql_dir.glob("*.sql")) if NUMBERED_SCRIPT.match(p.name)}
