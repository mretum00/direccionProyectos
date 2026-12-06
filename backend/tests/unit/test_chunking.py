import pytest

from rag.ingestion.catalog import FichaDocumento
from rag.ingestion.chunking import trocear, ventanas
from rag.ingestion.loader import Apartado, DocumentoLeido


def _documento(tipo: str, texto: str, apartados: list[Apartado]) -> DocumentoLeido:
    ficha = FichaDocumento("DOC.pdf", "HTM240-XXX-001", tipo, False, ["V1.0", "V2.0"], {})
    return DocumentoLeido(ficha, "HTM240-XXX-001 — Prueba", texto, [0], apartados)


def test_ventanas_respetan_tamano_y_solapan():
    texto = " ".join(f"Frase número {i} del texto de prueba." for i in range(60))
    trozos = ventanas(texto, 0, len(texto), 300, 60)
    assert len(trozos) > 3
    assert all(len(t) <= 300 for _, t in trozos)
    for (inicio_a, a), (inicio_b, _) in zip(trozos, trozos[1:]):
        assert inicio_b < inicio_a + len(a)   # hay solapamiento


def test_ventanas_rechazan_parametros_invalidos():
    with pytest.raises(ValueError):
        ventanas("abc", 0, 3, 100, 100)


def test_catalogo_una_entrada_por_padre():
    texto = ("CMP-01 — Bomba A • Función: impulsar el refrigerante del motor. "
             "CMP-02 — Bomba B • Función: refrigerar la batería de alta tensión.")
    inicio_b = texto.index("CMP-02")
    documento = _documento("CAT", texto, [Apartado(0, "CMP-01"), Apartado(inicio_b, "CMP-02")])
    troceado = trocear(documento, 1400, 150, 3500)
    assert [p.seccion for p in troceado.padres] == ["CMP-01", "CMP-02"]
    assert all(h.padre_id in {p.id for p in troceado.padres} for h in troceado.hijos)


def test_procedimiento_corto_es_un_unico_padre_con_hijos_por_apartados():
    partes = ["Objetivo comprobar la bomba auxiliar.", "Perfil autorizado Técnico Nivel 2 con formación.",
              "Pasos 1. Activar la bomba. 2. Medir el caudal a los 15 segundos."]
    texto = " ".join(partes)
    apartados, posicion = [], 0
    for parte, etiqueta in zip(partes, ["Objetivo", "Perfil autorizado", "Pasos"]):
        apartados.append(Apartado(posicion, etiqueta))
        posicion += len(parte) + 1
    troceado = trocear(_documento("PRC", texto, apartados), 1400, 150, 3500)
    assert len(troceado.padres) == 1 and troceado.padres[0].texto == texto
    assert troceado.hijos[0].seccion.startswith("Introducción") or "Objetivo" in troceado.hijos[0].seccion


def test_glosario_un_padre_por_vineta():
    texto = "• Ventilador a tope: electroventilador al 100 %. • Se calienta: sobretemperatura del motor."
    troceado = trocear(_documento("DIC", texto, []), 1400, 150, 3500)
    assert [p.seccion for p in troceado.padres] == ["Ventilador a tope", "Se calienta"]
