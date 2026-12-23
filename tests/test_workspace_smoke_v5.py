from pathlib import Path

from srstudio.app.workspace import SRStudioWorkspace
from srstudio.products.database import ProductDatabase
from srstudio.templates.registry import TemplateRegistry


def test_professional_workspace_modules_import() -> None:
    assert SRStudioWorkspace is not None


def test_professional_services_construct_in_isolated_paths(tmp_path: Path) -> None:
    templates = TemplateRegistry(tmp_path / "templates")
    assert len(templates.all()) >= 6
    database = ProductDatabase(tmp_path / "products.sqlite3")
    assert database.path.exists()
