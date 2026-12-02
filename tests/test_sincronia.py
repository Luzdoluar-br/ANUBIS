"""Sincronia do núcleo: copiar para outro repositório, provar que está em dia e acusar edição direta na cópia."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import sincronizar_nucleo as sn  # noqa: E402


def _origem(tmp_path: Path) -> Path:
    o = tmp_path / "origem"
    (o / "nucleo").mkdir(parents=True)
    (o / "tests").mkdir()
    (o / "nucleo" / "__init__.py").write_text("__version__ = '1'\n", encoding="utf-8")
    (o / "nucleo" / "a.py").write_text("x = 1\r\n", encoding="utf-8")
    (o / "tests" / "test_a.py").write_text("def test_a(): pass\n", encoding="utf-8")
    (o / "tests" / "test_ecossistema.py").write_text("# só da matriz\n", encoding="utf-8")
    (o / "tests" / "test_projeto_istar.py").write_text("# só do projeto\n", encoding="utf-8")
    (o / "requirements.txt").write_text("discord.py\n", encoding="utf-8")
    return o


def test_sincronizar_copia_so_o_nucleo_e_escreve_manifesto(tmp_path):
    o, d = _origem(tmp_path), tmp_path / "destino"
    (d / "bot").mkdir(parents=True)
    (d / "bot" / "projeto.json").write_text("{}", encoding="utf-8")
    (d / ".env").write_text("SEGREDO=1", encoding="utf-8")
    n = sn.sincronizar(o, d)
    assert n == 4 and (d / "nucleo" / "a.py").exists() and (d / "tests" / "test_a.py").exists() and (d / "requirements.txt").exists()
    assert not (d / "tests" / "test_ecossistema.py").exists() and not (d / "tests" / "test_projeto_istar.py").exists()
    assert (d / "bot" / "projeto.json").read_text() == "{}" and (d / ".env").read_text() == "SEGREDO=1", "nada do projeto é tocado"
    assert (d / sn.MARCADOR).exists() and sn.ler_manifesto(d / sn.MANIFESTO) == sn.calcular_manifesto(o)
    assert sn.verificar(o, d) == []


def test_edicao_direta_na_copia_e_arquivo_sobrando_sao_detectados(tmp_path):
    o, d = _origem(tmp_path), tmp_path / "destino"
    sn.sincronizar(o, d)
    (d / "nucleo" / "a.py").write_text("x = 2\n", encoding="utf-8")
    (d / "nucleo" / "novo.py").write_text("y = 1\n", encoding="utf-8")
    dif = sn.verificar(o, d)
    assert "mudou: nucleo/a.py" in dif
    assert sn.diferencas(sn.calcular_manifesto(o), sn.calcular_manifesto(d)) == dif


def test_mudar_a_origem_deixa_a_copia_desatualizada_ate_sincronizar(tmp_path):
    o, d = _origem(tmp_path), tmp_path / "destino"
    sn.sincronizar(o, d)
    (o / "nucleo" / "a.py").write_text("x = 3\n", encoding="utf-8")
    assert sn.verificar(o, d) == ["mudou: nucleo/a.py"]
    sn.sincronizar(o, d)
    assert sn.verificar(o, d) == []


def test_sincronizar_apaga_arquivo_de_nucleo_que_saiu_da_origem(tmp_path):
    o, d = _origem(tmp_path), tmp_path / "destino"
    (o / "nucleo" / "velho.py").write_text("z = 1\n", encoding="utf-8")
    sn.sincronizar(o, d)
    (o / "nucleo" / "velho.py").unlink()
    sn.sincronizar(o, d)
    assert not (d / "nucleo" / "velho.py").exists()


def test_fim_de_linha_do_windows_nao_gera_falso_alarme(tmp_path):
    o, d = _origem(tmp_path), tmp_path / "destino"
    (o / "nucleo" / "a.py").write_bytes(b"x = 1\r\n")  # origem com CRLF (Windows)
    sn.sincronizar(o, d)
    (d / "nucleo" / "a.py").write_bytes(b"x = 1\n")  # cópia com LF (git em Linux): mesmo conteúdo
    assert sn.verificar(o, d) == []


def test_cli_verificar_devolve_codigo_de_saida(tmp_path, capsys):
    o, d = _origem(tmp_path), tmp_path / "destino"
    d.mkdir()
    assert sn.main(["--verificar", "--destino", str(d)]) == 1  # nunca sincronizado
    assert "DIVERGIU" in capsys.readouterr().out
