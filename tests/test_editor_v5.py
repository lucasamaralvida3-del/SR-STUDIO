from srstudio.core.models import Product, ProductCard, StudioProject
from srstudio.editor.layout import Rect
from srstudio.export.renderer import FlyerRenderer
from srstudio.templates.registry import TemplateRegistry


def test_template_registry_seeds_defaults(tmp_path) -> None:
    registry = TemplateRegistry(tmp_path)
    registry.seed_defaults()
    templates = registry.list()
    assert len(templates) >= 6
    assert any(item.id == "quinta-file" for item in templates)


def test_renderer_creates_page_without_external_assets() -> None:
    project = StudioProject()
    product = Product(original_name="CAFÉ TESTE 500G", price="15,99")
    project.products.append(product)
    project.pages[0].cards.append(ProductCard(product_id=product.id, x=20, y=20, width=280, height=220))
    image = FlyerRenderer().render_page(project, project.pages[0], scale=0.25)
    assert image.size == (270, 338)
