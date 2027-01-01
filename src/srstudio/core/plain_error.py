"""O erro em palavras de quem usa: o que houve e o que fazer. O detalhe técnico vai para o registro."""
from __future__ import annotations

import errno
import json
import sqlite3
import sys
import zipfile
from pathlib import Path
from urllib.error import HTTPError, URLError

OPEN_ELSEWHERE = {5, 32, 33}  # acesso negado e arquivo em uso, nos números do Windows
GONE = "O programa foi tirado do lugar enquanto estava aberto, quase sempre pelo antivírus. Salve o que puder, feche e abra de novo pelo SR Studio Beta."
OFFLINE = "Sem acesso à internet. Confira a conexão e tente de novo."


def plain_error(exc: BaseException) -> str:
    """As nossas mensagens passam como estão; as do Windows e do Python viram uma frase."""
    cause = exc.__cause__ if isinstance(exc.__cause__, OSError) else exc
    code = getattr(cause, "winerror", None)
    if getattr(sys, "frozen", False) and isinstance(exc, OSError) and str(exc.filename or "") == sys.executable:
        return GONE
    name = Path(str(getattr(cause, "filename2", None) or getattr(cause, "filename", None) or "").replace("\\", "/")).name
    if isinstance(cause, PermissionError) or code in OPEN_ELSEWHERE:
        return f"O Windows não deixou gravar {name or 'o arquivo'}. Se ele estiver aberto em outro programa, feche-o e tente de novo."
    if getattr(cause, "errno", None) == errno.ENOSPC or code == 112:
        return "O disco está cheio. Libere espaço e tente de novo."
    if isinstance(cause, HTTPError):
        return f"O servidor não respondeu como esperado ({cause.code}). Tente de novo daqui a pouco."
    if isinstance(cause, (URLError, TimeoutError, ConnectionError)):
        return OFFLINE
    if isinstance(cause, FileNotFoundError) and name:
        return f"Não encontrei {name}. Ele pode ter sido movido ou apagado, ou o pendrive foi tirado."
    if isinstance(cause, (FileExistsError, NotADirectoryError, IsADirectoryError)):
        return "Não dá para gravar nesse lugar. Escolha outra pasta ou outro nome."
    if isinstance(exc, MemoryError):
        return "Faltou memória no computador. Feche outros programas e tente de novo."
    if isinstance(exc, zipfile.BadZipFile):
        return "O arquivo está com defeito, incompleto ou protegido com senha."
    if type(exc).__name__ == "InvalidFileException":
        return "Este arquivo não é uma planilha do Excel (.xlsx)."
    if isinstance(exc, sqlite3.Error):
        if "locked" in str(exc) or "busy" in str(exc):
            return "Os dados estão em uso por outra janela do SR Studio. Espere um instante e tente de novo."
        return "Não consegui ler os dados guardados. Se repetir, volte uma cópia de segurança em Configurações."
    if type(exc).__name__ == "UnidentifiedImageError":
        return "Este arquivo não é uma imagem que dê para abrir."
    text = str(exc).strip()
    ours = type(exc).__module__.startswith("srstudio") or (
        isinstance(exc, (ValueError, RuntimeError, OSError)) and not isinstance(exc, (json.JSONDecodeError, UnicodeError, NotImplementedError, RecursionError)))
    if ours and text and "[Errno" not in text and "[WinError" not in text:
        return text
    return f"Algo inesperado aconteceu ({type(exc).__name__}). O detalhe ficou no registro de erros."


__all__ = ["GONE", "OFFLINE", "plain_error"]
