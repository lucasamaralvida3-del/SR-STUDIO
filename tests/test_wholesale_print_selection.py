from types import SimpleNamespace
from srstudio.app.professional_posters import _PosterQueueMixin


class Queue(_PosterQueueMixin):
    is_wholesale = True

    def __init__(self, products):
        self.products = products
        self.values = {}
        self.tree = SimpleNamespace(
            exists=lambda key: key != "hidden",
            set=lambda key, column, value: self.values.update({key: value}),
            get_children=lambda: ("visible",),
        )
        self.count_label = SimpleNamespace(configure=lambda **kwargs: None)
        self.on_changed = None

    def _queue_products(self):
        return self.products


def item(id, status=None):
    return SimpleNamespace(id=id, metadata={"atacado_status": status})


def test_print_selection_independent_of_visible_rows():
    a, b = item("visible", "NOVO"), item("hidden", "ALTERADO")
    queue = Queue([a, b])
    assert queue._selected_products() == [a, b]
    queue._toggle_visible_print_selection()
    assert queue._selected_products() == [b]
    assert queue.products == [a, b]
    assert queue.values["visible"] == "☐"
    queue._toggle_visible_print_selection()
    assert queue._selected_products() == [a, b]


def test_clear_all_never_falls_back_to_printing_everything():
    a, b = item("visible", "NOVO"), item("hidden", "SEM ALTERAÇÃO")
    queue = Queue([a, b])
    assert queue._selected_products() == [a]
    queue._clear_print_selection()
    assert queue._selected_products() == []
    assert queue.products == [a, b]
    queue._select_all()
    assert queue._selected_products() == [a, b]
    restored = Queue([a, b])
    assert restored._selected_products() == [a, b]
