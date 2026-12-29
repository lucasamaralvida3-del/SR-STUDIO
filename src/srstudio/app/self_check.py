from __future__ import annotations

"""Conferência do programa já empacotado, sem abrir janela.

O pacote do programa principal não leva Qt, vídeo nem recorte de fotos: isso roda no Estúdio, que é outro
processo. Aqui a montagem confere que tudo o que o programa principal usa abre sem essas bibliotecas.
"""

from importlib import import_module
from pathlib import Path
import json
import pkgutil

FLAG = "--self-check"
OUTSIDE = ("zxingcpp",)  # partes de fora que o programa usa sem parar quando faltam: aqui a falta aparece
PACKAGES = ("access", "app", "core", "diagnostics", "importers", "mobile", "posters", "products", "projects", "settings", "updater", "validation", "workflows")


def _module_names(package: str) -> list[str]:
    root = import_module(f"srstudio.{package}")
    return [root.__name__, *(item.name for item in pkgutil.walk_packages(getattr(root, "__path__", []), root.__name__ + "."))]


def _studio_answers() -> dict[str, int]:
    """O que o programa principal pede ao código do Estúdio sem abrir o Estúdio."""

    from srstudio.graphics2.mobile_job import options
    from srstudio.graphics2.studio_gallery import load_gallery

    choices = options()
    return {"campanhas": len(choices["campaigns"]), "modelos": len(choices["models"]), "fotos": len(load_gallery().items)}


def check() -> dict[str, object]:
    failures: dict[str, str] = {}
    names: list[str] = []
    for package in PACKAGES:
        for name in _module_names(package):
            names.append(name)
            try:
                import_module(name)
            except Exception as error:  # noqa: BLE001 - a lista inteira interessa, não só a primeira falha
                failures[name] = f"{type(error).__name__}: {error}"
    for name in OUTSIDE:
        try:
            import_module(name)
        except ImportError as error:
            failures[name] = str(error)
    answers: dict[str, int] = {}
    try:
        answers = _studio_answers()
    except Exception as error:  # noqa: BLE001
        failures["srstudio.graphics2"] = f"{type(error).__name__}: {error}"
    return {"ok": not failures and bool(answers.get("campanhas")), "modulos": len(names), "respostas": answers, "falhas": failures}


def main(argv: list[str]) -> int:
    report = check()
    if argv:
        Path(argv[0]).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if report["ok"] else 3
