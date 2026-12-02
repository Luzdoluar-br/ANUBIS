"""Copia o núcleo técnico (nucleo/ e seus testes) do repositório ANUBIS para os repositórios dos outros projetos, e prova que as cópias não divergiram.
O núcleo é a única parte compartilhada; cada projeto continua com bot/, banco, personalidade e configuração próprios.

Uso:
    python tools/sincronizar_nucleo.py                  # copia para ../MINEISTAR e ../MINEPCTC
    python tools/sincronizar_nucleo.py --verificar      # só confere (sai com 1 se alguma cópia divergiu)
    python tools/sincronizar_nucleo.py --destino PASTA  # outro destino
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DESTINOS_PADRAO = ("MINEISTAR", "MINEPCTC")
MARCADOR = "NUCLEO_VENDORIZADO"
MANIFESTO = "MANIFESTO.sha256"
ARQUIVOS_RAIZ = ("requirements.txt", "requirements-dev.txt", "pytest.ini")
TESTES_SO_DA_MATRIZ = {"test_ecossistema.py", "test_sincronia.py"}  # testam o cog da Solaris e a própria ferramenta de sincronia


def hash_arquivo(caminho: Path) -> str:
    return hashlib.sha256(caminho.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def arquivos_do_nucleo(raiz: Path) -> list[Path]:
    """Tudo que faz parte do núcleo compartilhado, relativo à raiz do repositório."""
    lista = [p.relative_to(raiz) for p in sorted((raiz / "nucleo").rglob("*.py")) if "__pycache__" not in p.parts]
    lista += [p.relative_to(raiz) for p in sorted((raiz / "tests").glob("*.py")) if p.name not in TESTES_SO_DA_MATRIZ and not p.name.startswith("test_projeto_")]
    lista += [Path(n) for n in ARQUIVOS_RAIZ if (raiz / n).exists()]
    return lista


def calcular_manifesto(raiz: Path) -> dict[str, str]:
    return {str(a).replace("\\", "/"): hash_arquivo(raiz / a) for a in arquivos_do_nucleo(raiz)}


def texto_manifesto(m: dict[str, str]) -> str:
    return "".join(f"{h}  {nome}\n" for nome, h in sorted(m.items()))


def ler_manifesto(caminho: Path) -> dict[str, str]:
    saida: dict[str, str] = {}
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        if linha.strip():
            h, _, nome = linha.partition("  ")
            saida[nome.strip()] = h.strip()
    return saida


def diferencas(esperado: dict[str, str], atual: dict[str, str]) -> list[str]:
    """Lista legível do que mudou entre o manifesto e a pasta."""
    d = [f"mudou: {n}" for n in sorted(esperado) if n in atual and esperado[n] != atual[n]]
    d += [f"faltando: {n}" for n in sorted(esperado) if n not in atual]
    d += [f"sobrando: {n}" for n in sorted(atual) if n not in esperado]
    return d


def sincronizar(origem: Path, destino: Path) -> int:
    """Copia o núcleo para `destino` e apaga arquivos de núcleo que não existem mais na origem. Nunca toca em bot/, dados/, .env ou na documentação do projeto."""
    manifesto = calcular_manifesto(origem)
    for sub in ("nucleo",):
        alvo = destino / sub
        if alvo.exists():
            shutil.rmtree(alvo)
    for p in (destino / "tests").glob("*.py") if (destino / "tests").exists() else []:
        if p.name not in TESTES_SO_DA_MATRIZ and not p.name.startswith("test_projeto_") and p.name != "test_projeto.py":
            p.unlink()
    for nome in manifesto:
        alvo = destino / nome
        alvo.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(origem / nome, alvo)
    (destino / MARCADOR).write_text(f"Núcleo copiado de ANUBIS/nucleo por tools/sincronizar_nucleo.py. Não edite nucleo/ aqui: edite no repositório ANUBIS e sincronize.\n", encoding="utf-8")
    (destino / MANIFESTO).write_text(texto_manifesto(manifesto), encoding="utf-8")
    return len(manifesto)


def verificar(origem: Path, destino: Path) -> list[str]:
    """Compara a cópia (destino) com a origem. Lista vazia = em dia."""
    if not (destino / MANIFESTO).exists():
        return ["sem MANIFESTO.sha256 (núcleo nunca sincronizado)"]
    return diferencas(calcular_manifesto(origem), calcular_manifesto(destino))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--destino", action="append", help="pasta de destino (repetível)")
    ap.add_argument("--verificar", action="store_true", help="só confere, não copia")
    a = ap.parse_args(argv)
    destinos = [Path(d).resolve() for d in a.destino] if a.destino else [RAIZ.parent / n for n in DESTINOS_PADRAO]
    codigo = 0
    for d in destinos:
        if not d.exists():
            print(f"[pulado] {d} não existe")
            continue
        if a.verificar:
            dif = verificar(RAIZ, d)
            print(f"[{'em dia' if not dif else 'DIVERGIU'}] {d.name}")
            for linha in dif:
                print("   ", linha)
            codigo |= 1 if dif else 0
        else:
            print(f"[copiado] {d.name}: {sincronizar(RAIZ, d)} arquivos")
    return codigo


if __name__ == "__main__":
    sys.exit(main())
