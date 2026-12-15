"""A lista de siglas do monitor (backend) é a mesma oferecida na tela (front)."""

import json
import re
import shutil
import subprocess
from pathlib import Path

from gestaolegal.services.djen_monitoramento_service import TRIBUNAIS_DJEN

FRONT = Path(__file__).resolve().parents[2] / "web/src/lib/utils/tribunais-djen.ts"


def siglas_do_front(tmp_path):
    """Avalia o arquivo real do front (inclusive os TRTs gerados), sem copiar valores."""
    node = shutil.which("node")
    assert node, "node é necessário para conferir a lista de tribunais do front"
    codigo = re.sub(
        r"export const TRIBUNAIS_DJEN\s*:[^=]+=", "export const TRIBUNAIS_DJEN =",
        FRONT.read_text(encoding="utf-8"),
    )
    modulo = tmp_path / "tribunais.mjs"
    modulo.write_text(codigo, encoding="utf-8")
    saida = subprocess.run(
        [node, "--input-type=module", "-e",
         f"const m = await import({json.dumps(modulo.as_uri())});"
         "console.log(JSON.stringify(m.TRIBUNAIS_DJEN.flatMap((g) => g.siglas)))"],
        capture_output=True, text=True, check=True,
    ).stdout
    return json.loads(saida)


def test_siglas_de_tribunal_iguais_no_front_e_no_back(tmp_path):
    front = [s.strip().upper() for s in siglas_do_front(tmp_path)]
    assert len(front) == len(set(front)), "sigla repetida no front"
    somente_front = sorted(set(front) - TRIBUNAIS_DJEN)
    somente_back = sorted(TRIBUNAIS_DJEN - set(front))
    assert (somente_front, somente_back) == ([], []), dict(
        somente_front=somente_front, somente_back=somente_back
    )
