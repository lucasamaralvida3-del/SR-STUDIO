from pathlib import Path

from srstudio.app.commands import CommandRegistry, StudioCommand
from srstudio.diagnostics.crash_guard import CrashGuard
from srstudio.projects.recent import RecentProjectsStore
from srstudio.settings.features import FeatureFlagStore, FeatureFlags


def test_command_registry_search_and_execute() -> None:
    called = []
    registry = CommandRegistry()
    registry.register(StudioCommand("project.save", "Salvar projeto", "Projeto", "Ctrl+S", ("gravar",), lambda: called.append(True)))
    assert registry.search("salvar")[0].id == "project.save"
    registry.execute("project.save")
    assert called == [True]


def test_recent_projects_store_roundtrip(tmp_path: Path) -> None:
    project = tmp_path / "oferta.srproject"
    project.write_text("{}", encoding="utf-8")
    store = RecentProjectsStore(tmp_path / "recent.json")
    items = store.touch(project, "Oferta")
    assert items[0].name == "Oferta"
    store.set_favorite(project, True)
    assert store.load()[0].favorite is True


def test_feature_flags_roundtrip(tmp_path: Path) -> None:
    store = FeatureFlagStore(tmp_path / "features.json")
    flags = FeatureFlags()
    flags.set("developer_mode", True)
    store.save(flags)
    assert store.load().enabled("developer_mode") is True


def test_crash_guard_records_report(tmp_path: Path) -> None:
    guard = CrashGuard(tmp_path, version="5.0-test")
    try:
        raise RuntimeError("teste")
    except RuntimeError as exc:
        report = guard.capture(type(exc), exc, exc.__traceback__, "promo.srproject")
    assert report.exception_type == "RuntimeError"
    assert guard.should_offer_safe_mode() is True
    guard.clear()
    assert guard.last_report() is None
