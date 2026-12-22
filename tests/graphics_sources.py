"""O código do Estúdio foi dividido em arquivos por assunto (Beta 1.17). Os testes que conferem o texto leem o conjunto."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src" / "srstudio" / "graphics2"
HOST = ("qt_host", "host_common", "host_bridge", "host_files", "host_photos", "host_export", "host_tv", "host_edit")
ROUTER = ("command_router", "command_result", "commands_items", "commands_pages", "commands_offers", "commands_slots")


def _join(names) -> str:
    return "\n".join((ROOT / f"{name}.py").read_text(encoding="utf-8") for name in names)


def host_source() -> str:
    return _join(HOST)


def router_source() -> str:
    return _join(ROUTER)
