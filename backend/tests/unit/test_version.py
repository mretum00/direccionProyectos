from rag.query.version import comprobar_coherencia, extraer_versiones_mencionadas, validar_version_seleccionada


def test_extrae_formas_habituales_de_version():
    assert extraer_versiones_mencionadas("en la v2 y en la versión 1.1") == ["V2.0", "V1.1"]
    assert extraer_versiones_mencionadas("12 V 3 veces a 1.5 bar") == []


def test_version_seleccionada_vacia_o_desconocida():
    assert validar_version_seleccionada("").tipo == "engine_version"
    assert "V9.0" in validar_version_seleccionada("V9.0").mensaje
    assert validar_version_seleccionada("V1.1") is None


def test_coherencia():
    assert comprobar_coherencia("¿y en V2.0?", "V2.0") is None
    assert comprobar_coherencia("en la v1", "V1.1") is None
    assert comprobar_coherencia("¿y en V2.0?", "V1.0").tipo == "version_mismatch"
    assert comprobar_coherencia("compara V1.0 con V2.0", "V1.0") is None   # incluye la seleccionada
    assert comprobar_coherencia("compara V1.1 con V2.0", "V1.0").tipo == "version_comparison"
