"""Genera la base de datos del RAG desde cero a partir de los manuales.

Ejecutar desde backend/:
    python -m rag.ingestion.build_index

Pasos: leer y limpiar cada documento -> trocear según su tipo -> calcular los vectores por
lotes -> guardar documento, bloques y fragmentos -> verificar la BD. Si la verificación
encuentra errores, la BD se borra: el backend nunca debe servir un índice incompleto.
Los parámetros del índice (modelo, tamaños) se guardan en la tabla rag_meta y el backend
los compara con su configuración al arrancar.
"""

from __future__ import annotations

import io
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from config import ENGINE_VERSIONS, settings  # noqa: E402
from db.models import RAG_SCHEMA_VERSION, RagChunk, RagDocument, RagParent  # noqa: E402
from db.repositories import RagRepository  # noqa: E402
from rag import embeddings  # noqa: E402
from rag.ingestion.catalog import ficha  # noqa: E402
from rag.ingestion.chunking import Troceado, texto_para_vector, trocear  # noqa: E402
from rag.ingestion.loader import DocumentoLeido, leer_documento, listar_archivos, total_declarado  # noqa: E402

if isinstance(sys.stdout, io.TextIOWrapper):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def parametros_indice() -> dict[str, str]:
    """Parámetros que deben coincidir entre la ingesta y el backend."""
    return {
        "schema_version": RAG_SCHEMA_VERSION,
        "embedding_model": settings.embedding_model,
        "chunk_max_chars": str(settings.rag_chunk_max_chars),
        "chunk_overlap": str(settings.rag_chunk_overlap),
        "parent_max_chars": str(settings.rag_parent_max_chars),
    }


def _entradas_detectadas(documento: DocumentoLeido, troceado: Troceado) -> int | None:
    if documento.ficha.tipo == "DIC":
        return len(troceado.padres)
    if documento.ficha.tipo in ("CAT", "DTC", "HIS"):
        return len({a.etiqueta for a in documento.apartados})
    return None


def indexar(documento: DocumentoLeido, repositorio: RagRepository) -> tuple[Troceado, list[str]]:
    """Trocea, vectoriza y guarda un documento. Devuelve el troceado y los avisos."""
    avisos = list(documento.avisos)
    troceado = trocear(
        documento,
        max_hijo=settings.rag_chunk_max_chars,
        solape=settings.rag_chunk_overlap,
        max_padre_documento=settings.rag_parent_max_chars,
    )
    if not troceado.hijos:
        raise ValueError("no se generó ningún fragmento")

    textos = [texto_para_vector(documento.titulo, h.seccion, h.texto) for h in troceado.hijos]
    limite = embeddings.max_tokens()
    largos = sum(1 for t in textos if embeddings.contar_tokens(t) > limite)
    if largos:
        avisos.append(f"{largos} fragmento(s) superan los {limite} tokens del modelo y se truncarán")
    vectores = embeddings.codificar_pasajes(textos)

    ficha_doc = documento.ficha
    repositorio.add_document(
        RagDocument(
            doc_id=ficha_doc.archivo,
            code=ficha_doc.codigo,
            title=documento.titulo,
            doc_type=ficha_doc.tipo,
            source_type=ficha_doc.tipo_fuente,
            versions=json.dumps(ficha_doc.versiones),
            version_notes=json.dumps(ficha_doc.notas_version, ensure_ascii=False),
            superseded=ficha_doc.sustituido,
            pages=documento.paginas,
        ),
        [
            RagParent(
                parent_id=p.id, doc_id=ficha_doc.archivo, section=p.seccion, page=p.pagina, text=p.texto,
                versions=json.dumps(p.versiones) if p.versiones else None,
            )
            for p in troceado.padres
        ],
        [
            RagChunk(
                chunk_id=h.id, parent_id=h.padre_id, doc_id=ficha_doc.archivo, section=h.seccion,
                page=h.pagina, text=h.texto, versions=json.dumps(h.versiones) if h.versiones else None,
                embedding=vector.tobytes(),
            )
            for h, vector in zip(troceado.hijos, vectores)
        ],
    )

    declarado = total_declarado(documento)
    encontradas = _entradas_detectadas(documento, troceado)
    if declarado is not None and encontradas is not None and declarado != encontradas:
        avisos.append(f"declara {declarado} entradas y se han detectado {encontradas}")
    return troceado, avisos


def verificar(repositorio: RagRepository) -> list[str]:
    """Errores que invalidan la BD (vacía, vectores mal formados, versiones desconocidas...)."""
    errores: list[str] = []
    documentos = {d.doc_id: d for d in repositorio.list_documents()}
    padres = {p.parent_id for p in repositorio.list_parents()}
    fragmentos = repositorio.list_chunks()
    if not fragmentos:
        return ["La BD no tiene ningún fragmento."]

    dimension = len(embeddings.codificar_consulta("prueba")) * 4
    por_version = dict.fromkeys(ENGINE_VERSIONS, 0)
    for documento in documentos.values():
        versiones = json.loads(documento.versions)
        if not versiones or any(v not in ENGINE_VERSIONS for v in versiones):
            errores.append(f"{documento.doc_id}: versiones no válidas {versiones}")
        if documento.superseded and set(versiones) == set(ENGINE_VERSIONS):
            errores.append(f"{documento.doc_id}: documento sustituido válido para todas las versiones")
        for version in versiones:
            if version in por_version:
                por_version[version] += 1

    for fragmento in fragmentos:
        if len(fragmento.embedding) != dimension:
            errores.append(f"{fragmento.chunk_id}: el vector no tiene el tamaño del modelo")
        elif abs(float(np.linalg.norm(np.frombuffer(fragmento.embedding, dtype=np.float32))) - 1.0) > 1e-3:
            errores.append(f"{fragmento.chunk_id}: el vector no está normalizado")
        if fragmento.parent_id not in padres:
            errores.append(f"{fragmento.chunk_id}: su bloque {fragmento.parent_id} no existe")
        if fragmento.doc_id not in documentos:
            errores.append(f"{fragmento.chunk_id}: su documento no existe")

    errores += [f"Ningún documento aplica a {v}" for v, total in por_version.items() if total == 0]
    return errores


def ejecutar() -> int:
    base = settings.manuals_dir
    if not base.is_dir():
        print(f"[!] No existe el directorio de manuales: {base}")
        return 1

    repositorio = RagRepository()
    try:
        repositorio.recreate()
    except PermissionError:
        print(f"[!] No se puede borrar {settings.db_path}: otro proceso la tiene abierta (¿el backend?).")
        return 1

    print(f"Modelo de embeddings: {settings.embedding_model}")
    print(f"Fragmentos: máx. {settings.rag_chunk_max_chars} caracteres, solape {settings.rag_chunk_overlap}\n")
    errores: list[str] = []
    total_padres = total_hijos = 0
    try:
        for ruta, archivo, sustituido in listar_archivos(str(base)):
            datos = ficha(archivo, sustituido)
            if datos is None:
                print(f"[-] {archivo}: sustituido sin vigencia para ninguna versión, se ignora")
                continue
            try:
                troceado, avisos = indexar(leer_documento(ruta, datos), repositorio)
            except Exception as exc:  # noqa: BLE001 - se informa y la BD se invalida al final
                errores.append(f"{archivo}: {exc}")
                print(f"[!] {archivo}: {exc}")
                continue
            total_padres += len(troceado.padres)
            total_hijos += len(troceado.hijos)
            print(f"[+] {archivo}: {len(troceado.padres)} bloques, {len(troceado.hijos)} fragmentos {datos.versiones}")
            for aviso in avisos:
                print(f"    [?] {aviso}")
    except KeyboardInterrupt:
        repositorio.delete_database()
        print("\n[!] Interrumpido: se elimina la BD incompleta.")
        return 1

    errores += verificar(repositorio)
    if errores:
        for error in errores:
            print(f"[ERROR] {error}")
        repositorio.delete_database()
        print("\nLa BD tenía errores y se ha eliminado.")
        return 1

    repositorio.set_meta({**parametros_indice(), "created_at": datetime.now(timezone.utc).isoformat()})
    print(f"\nBD generada en {settings.db_path}: {total_padres} bloques, {total_hijos} fragmentos.")
    return 0


if __name__ == "__main__":
    sys.exit(ejecutar())
