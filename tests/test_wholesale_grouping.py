from srstudio.core.models import Product
from srstudio.posters.wholesale_grouping import group_wholesale_variants


def product(code, name, **kwargs):
    values = dict(code=code, original_name=name, retail_price="5,83",
                  wholesale_price="3,69", quantity="12", unit="UN")
    values.update(kwargs)
    return Product(**values)


def test_fragrances_and_codes():
    a = product("1", "SABONETE PROTEX LAVANDA 85G", metadata={"atacado_status": "SEM ALTERAÇÃO"})
    b = product("2", "SABONETE PROTEX ERVA DOCE 85G", metadata={"atacado_status": "ALTERADO"})
    c = product("3", "SABONETE LUX ROSAS 85G")
    result = group_wholesale_variants([a, b, c])
    assert len(result) == 2
    assert result[0].name == "SABONETE PROTEX FRAGRÂNCIAS 85G"
    assert result[0].metadata["atacado_group_codes"] == ["1", "2"]
    assert result[0].metadata["atacado_status"] == "ALTERADO"
    assert result[0].metadata["atacado_group_members"][1]["original_name"] == b.original_name
    assert a.name == a.original_name
    assert result[1] is c


def test_flavors_same_brand_and_package():
    products = [
        product("1", "REFRIGERANTE FANTA 2L LARANJA"),
        product("2", "REFRIGERANTE FANTA 2 L UVA"),
        product("3", "REFRIGERANTE FANTA 2L ZERO UVA"),
        product("4", "REFRIGERANTE MINEIRO 2L UVA"),
        product("5", "REFRIGERANTE FANTA 1,5L UVA"),
    ]
    result = group_wholesale_variants(products)
    assert len(result) == 4
    assert result[0].name == "REFRIGERANTE FANTA 2L SABORES"
    assert result[0].metadata["atacado_group_codes"] == ["1", "2"]


def test_different_terms_never_share_a_poster():
    for fields in [
        {"retail_price": "6,00"}, {"wholesale_price": "3,70"},
        {"quantity": "6"}, {"unit": "KG"}, {"cpf_limit": "24"},
        {"validity": "20/12/2026"}, {"metadata": {"never_group": True}},
    ]:
        a = product("1", "SUCO DEL VALLE UVA 1L")
        b = product("2", "SUCO DEL VALLE LARANJA 1L", **fields)
        assert group_wholesale_variants([a, b]) == [a, b]


def test_decimal_pack_sizes_and_brand_names_not_removed():
    a = product("1", "SUCO DEL VALLE UVA 1,5L")
    b = product("2", "SUCO DEL VALLE LARANJA 15L")
    c = product("3", "SUCO UVA 1L")
    d = product("4", "SUCO LARANJA 1L")
    assert group_wholesale_variants([a, b, c, d]) == [a, b, c, d]


def test_ambiguous_variants_stay_separate():
    a = product("1", "IOGURTE NESTLE MORANGO BANANA 170G")
    b = product("2", "IOGURTE NESTLE UVA BANANA 170G")
    assert group_wholesale_variants([a, b]) == [a, b]


def test_duplicate_description_does_not_create_variant_group():
    a = product("1", "SABONETE PROTEX LAVANDA 85G")
    b = product("2", "SABONETE PROTEX LAVANDA 85G")
    assert group_wholesale_variants([a, b]) == [a, b]
