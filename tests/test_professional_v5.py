from srstudio.core.models import Product, ProductCard, StudioProject
from srstudio.validation.quality import QualityInspector


def test_quality_inspector_flags_missing_images() -> None:
    project = StudioProject()
    product = Product(original_name="TESTE", price="9,99")
    project.products.append(product)
    project.pages[0].cards.append(ProductCard(product_id=product.id, x=30, y=30))
    report = QualityInspector().inspect(project)
    image_metric = next(item for item in report.metrics if item.name == "Imagens")
    assert image_metric.score == 0
    assert 0 <= report.total <= 100
