from rag.retrieval.context import construir_contexto
from rag.retrieval.search import buscar


def test_usa_el_bloque_padre_y_numera_las_referencias(base_falsa):
    contexto = construir_contexto(buscar("Aparece HTM-0105", "V2.0", 3), "V2.0", 9000)
    assert [b.ref for b in contexto] == [f"F{i}" for i in range(1, len(contexto) + 1)]
    assert contexto[0].texto == base_falsa["DTC.pdf#S5"]


def test_respeta_el_presupuesto_de_caracteres(base_falsa):
    resultados = buscar("bomba caudal electroventilador termostato", "V2.0", 10)
    contexto = construir_contexto(resultados, "V2.0", 400)
    assert sum(len(b.texto) for b in contexto) <= 400 or len(contexto) == 1


def test_incluye_la_nota_de_version_del_documento(base_falsa):
    contexto = construir_contexto(buscar("activar la bomba auxiliar y medir el caudal", "V1.0", 5), "V1.0", 9000)
    prc = next(b for b in contexto if b.documento.doc_id == "PRC-003.pdf")
    assert "3-5 A" in prc.nota_version
