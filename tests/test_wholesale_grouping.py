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
    assert result[0].name == "SABONETE PROTEX 85G FRAGRÂNCIAS"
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


def test_fragrance_label_after_measure_and_mixed_description_order():
    products = [
        product("1", "AMACIANTE YPÊ LAVANDA 2 L"),
        product("2", "AMACIANTE YPE 2L ACONCHEGO"),
        product("3", "AMACIANTE YPE CARINHO 2L"),
        product("4", "AMACIANTE DOWNY LAVANDA 2L"),
        product("5", "AMACIANTE YPE LAVANDA 1,5L"),
    ]
    result = group_wholesale_variants(products)
    assert len(result) == 3
    assert result[0].name == "AMACIANTE YPÊ 2L FRAGRÂNCIAS"
    assert result[0].metadata["atacado_group_codes"] == ["1", "2", "3"]


def test_flavor_label_after_measure_and_preserves_decimal_comma():
    a = product("1", "REFRIGERANTE FANTA UVA 1,5L")
    b = product("2", "REFRIGERANTE FANTA 1,5 L LARANJA")
    assert group_wholesale_variants([a, b])[0].name == "REFRIGERANTE FANTA 1,5L SABORES"


def test_red_bull_variants_from_operator_report():
    descriptions = [
        ("76030", "ENERGÉTICO RED BULL 250ML AMORA"),
        ("64442", "ENERGÉTICO RED BULL 250ML CERVEJA E FRUTA VERMELHAS"),
        ("68738", "ENERGÉTICO RED BULL 250ML MELÃO MARACUJÁ"),
        ("35284", "ENERGÉTICO RED BULL 250ML MORANGO E PÊSSEGO"),
        ("308724", "ENERGÉTICO RED BULL 250ML ORIGINAL"),
        ("76026", "ENERGÉTICO RED BULL 250ML POMELO"),
        ("a", "ENERGÉTICO RED BULL 250ML UVA"),
        ("b", "ENERGÉTICO RED BULL 250ML LARANJA"),
        ("422291", "ENERGÉTICO RED BULL 250ML SUGAR FREE"),
        ("83343", "ENERGÉTICO RED BULL 250ML ZERO"),
    ]
    products = [product(c, n, retail_price="11,64", wholesale_price="10,71", quantity="8")
                for c, n in descriptions]
    result = group_wholesale_variants(products)
    assert len(result) == 3
    assert result[0].name == "ENERGÉTICO RED BULL 250ML SABORES"
    assert result[0].metadata["atacado_group_codes"] == [c for c, _ in descriptions[:8]]
    assert [p.code for p in result[1:]] == ["422291", "83343"]


def test_monster_english_variants_with_package_abbreviation():
    a = product("38857", "ENERGÉTICO MONSTER 473ML ULTRA WATERMELON")
    b = product("80775", "ENERGÉTICO MONSTER ULTRA STRAWBERRY LT 473ML")
    zero = product("189286", "ENERGÉTICO MONSTER 473ML ZERO AÇÚCAR")
    other_brand = product("4", "ENERGÉTICO RED BULL 473ML WATERMELON")
    result = group_wholesale_variants([a, b, zero, other_brand])
    assert len(result) == 3
    assert result[0].name == "ENERGÉTICO MONSTER ULTRA 473ML SABORES"
    assert result[0].metadata["atacado_group_codes"] == ["38857", "80775"]
    assert result[1:] == [zero, other_brand]


def test_red_bull_different_price_and_unrecognized_line_stay_separate():
    a = product("1", "ENERGÉTICO RED BULL 250ML AMORA")
    b = product("2", "ENERGÉTICO RED BULL 250ML POMELO")
    c = product("3", "ENERGÉTICO RED BULL 250ML ORIGINAL", wholesale_price="4,00")
    d = product("4", "ENERGÉTICO RED BULL 250ML EDICAO ESPECIAL UVA")
    result = group_wholesale_variants([a, b, c, d])
    assert len(result) == 3
    assert result[0].metadata["atacado_group_codes"] == ["1", "2"]
    assert result[1:] == [c, d]


def test_compound_flavors_in_other_families():
    a = product("1", "SUCO DEL VALLE MORANGO E PESSEGO 1L")
    b = product("2", "SUCO DEL VALLE MANGA 1L")
    result = group_wholesale_variants([a, b])
    assert len(result) == 1
    assert result[0].metadata["atacado_group_codes"] == ["1", "2"]


def test_ciss_report_reviewed_families():
    families = (
        ("AMACIANTE YPE 2L", "ACONCHEGO|AMOR|CARINHO|INTENSO|TERNURA", "AMACIANTE YPÊ 2L FRAGRÂNCIAS"),
        ("DETERGENTE YPE 500ML", "CAPIM LIMAO|CLEAR|CLEAR CARE|COCO|LIMAO|MACA|NEUTRO", "DETERGENTE YPÊ 500ML FRAGRÂNCIAS"),
        ("REFRESCO EM PO TANG 18G", "ABACAXI|AZUL ESPACIAL|GOIABA|GUARANA|LARANJA|LARANJA DOCINHA|LARANJA E MAMAO|LIMAO|MANGA|MARACUJA|MORANGO|TANGERINA|UVA|UVA INTENSA", "REFRESCO EM PÓ TANG 18G SABORES"),
        ("ISOTONICO GATORADE 500ML", "BERRY BLUE|FRUTAS CITRICAS|LARANJA|LIMAO|MARACUJA|MORANGO E MARACUJA|TANGERINA|UVA", "ISOTÔNICO GATORADE 500ML SABORES"),
        ("ISOTONICO POWERADE 500ML", "ATAQUE|CONTRA ATAQUE|FRUTAS TROPICAIS|LARANJA|LIMAO|MOUNTAIN BLAST|TANGERINA|UVA", "ISOTÔNICO POWERADE 500ML SABORES"),
        ("SABONETE LUX 85G", "BUQUE DE JASMIM|FLOR DE LOTUS|FLOR DE VERBENA|GARDENIA E OLEO DE AMENDOAS|LAVANDA|LIRIO AZUL|ORQUIDEA NEGRA|ROSAS FRANCESAS", "SABONETE LUX 85G FRAGRÂNCIAS"),
    )
    for prefix, variants, expected in families:
        items = [product(str(i), f"{prefix} {v}") for i, v in enumerate(variants.split("|"), 1)]
        result = group_wholesale_variants(items)
        assert len(result) == 1, prefix
        # Exact suffix and family membership; spelling corrections are separately tested.
        assert result[0].name.endswith(expected.split()[-2] + " " + expected.split()[-1])
        assert len(result[0].metadata["atacado_group_codes"]) == len(items)


def test_report_unit_inference_does_not_split_monster_ultra():
    items = [
        product("1", "ENERGETICO MONSTER 473ML ULTRA WATERMELON", source="atacado_report_782", unit="UN"),
        product("2", "ENERGETICO MONSTER ULTRA STRAWBERRY LT 473ML", source="atacado_report_782", unit="À LATA"),
        product("3", "ENERGETICO MONSTER 473ML ULTRA", source="atacado_report_782", unit="UN"),
    ]
    result = group_wholesale_variants(items)
    assert len(result) == 1
    assert result[0].metadata["atacado_group_codes"] == ["1", "2", "3"]
    assert result[0].unit == "UN"


def test_red_bull_report_aliases_and_sugarfree_line():
    names = [
        "ENERGETICO RED BULL 250ML AMORA",
        "ENERGETICO RED BULL 250ML CEREJA E FRUTAS VERMELHAS",
        "ENERGETICO RED BULL BLUEBERRY BAUNILHA 250ML",
        "RED BULL SUMMER NECTARINA 250ML",
        "ENERGETICO RED BULL SF 250ML BLUEBERRY BAUNILHA",
        "RED BULL SUGARFREE SUMMER MACA 250ML",
        "RED BULL SUGARFREE SUMMER NECTARINA 250ML",
        "ENERGETICO RED BULL 250ML SUGAR FREE",
        "ENERGETICO RED BULL 250ML ZERO",
    ]
    rows = [product(str(i), name) for i, name in enumerate(names, 1)]
    result = group_wholesale_variants(rows)
    assert len(result) == 3
    assert result[0].metadata["atacado_group_codes"] == ["1", "2", "3", "4"]
    assert result[1].metadata["atacado_group_codes"] == ["5", "6", "7", "8"]
    assert result[2].code == "9"


def test_ciss_report_keep_distinct_formula_and_size():
    names = ["SABONETE PROTEX 85G AVEIA", "SABONETE PROTEX 85G ERVA DOCE",
             "SABONETE PROTEX 85G BABY", "SABONETE PROTEX 85G MEN SPORTS",
             "SABONETE PROTEX 150G AVEIA", "SABONETE LUX 85G LAVANDA"]
    rows = [product(str(i), n) for i, n in enumerate(names, 1)]
    result = group_wholesale_variants(rows)
    assert len(result) == 5
    assert result[0].metadata["atacado_group_codes"] == ["1", "2"]
    assert [p.code for p in result[1:]] == ["3", "4", "5", "6"]
