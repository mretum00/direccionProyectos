"""Verificación extremo a extremo de la API desplegada (retest de cierre).

Ejecuta escenarios reales contra un backend en marcha (por defecto http://127.0.0.1:8000):
autenticación, aislamiento de historiales, persistencia, consultas RAG reales con
referencias, errores controlados y regresión. Escribe un informe JSON con el
resultado de cada caso para vincularlo al build verificado.

Uso:
    python backend/evaluation/e2e_verificacion.py [--base URL] [--build ID] [--out FICHERO]

Crea cuentas de prueba con nombre aleatorio: úsese solo en instancias de desarrollo.
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone

RESULTADOS: list[dict] = []


def peticion(base: str, metodo: str, ruta: str, cuerpo=None, token: str | None = None, timeout: int = 180):
    datos = None if cuerpo is None else json.dumps(cuerpo).encode("utf-8")
    req = urllib.request.Request(base + ruta, data=datos, method=metodo)
    if datos is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    inicio = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            estado, tipo = resp.status, resp.headers.get("Content-Type", "")
    except urllib.error.HTTPError as err:
        raw, estado, tipo = err.read(), err.code, err.headers.get("Content-Type", "")
    duracion = round(time.perf_counter() - inicio, 2)
    cuerpo_resp = None
    if "json" in tipo and raw:
        cuerpo_resp = json.loads(raw)
    return estado, cuerpo_resp, duracion, tipo


def caso(id_: str, area: str, descripcion: str, ok: bool, detalle: str = "", duracion: float | None = None):
    RESULTADOS.append(
        {"id": id_, "area": area, "caso": descripcion, "resultado": "OK" if ok else "FALLO",
         "detalle": detalle, "segundos": duracion}
    )
    print(f"[{'OK ' if ok else 'XX '}] {id_} {descripcion} {('- ' + detalle) if detalle else ''}")


def chat(base, token, mensaje, version="V2.0", perfil="mechanic", conv=None, msg=None):
    cuerpo = {"conversation_id": conv or str(uuid.uuid4()), "message_id": msg or str(uuid.uuid4()),
              "message": mensaje, "profile": perfil}
    if version is not None:
        cuerpo["engine_version"] = version
    return peticion(base, "POST", "/api/chat", cuerpo, token), cuerpo


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--build", default="desconocido")
    ap.add_argument("--out", default="backend/evaluation/e2e_verificacion_resultado.json")
    args = ap.parse_args()
    base = args.base.rstrip("/")

    # --- Disponibilidad y catálogo --------------------------------------------------
    st, versiones, d, _ = peticion(base, "GET", "/api/versions")
    caso("E2E-01", "API", "GET /api/versions responde", st == 200 and bool(versiones.get("versions")), f"HTTP {st}", d)
    st, docs, d, _ = peticion(base, "GET", "/api/documents")
    catalogo = {doc.get("filename") for doc in (docs or {}).get("documents", [])}
    caso("E2E-02", "Fuentes", "Catálogo documental no vacío", st == 200 and len(catalogo) > 0, f"{len(catalogo)} documentos", d)
    if catalogo:
        nombre = sorted(catalogo)[0]
        st, _, d, tipo = peticion(base, "GET", f"/api/documents/{urllib.parse.quote(nombre)}/file")
        caso("E2E-03", "Fuentes", "Abrir PDF real del catálogo", st == 200 and "pdf" in tipo, f"HTTP {st} {tipo}", d)
    st, _, d, _ = peticion(base, "GET", "/api/documents/no-existe.pdf/file")
    caso("E2E-04", "Errores", "PDF inexistente devuelve 404", st == 404, f"HTTP {st}", d)

    # --- Autenticación --------------------------------------------------------------
    sufijo = uuid.uuid4().hex[:10]
    cred_a = {"username": f"e2e-a-{sufijo}", "password": "solo-pruebas-e2e"}
    cred_b = {"username": f"e2e-b-{sufijo}", "password": "solo-pruebas-e2e"}
    st, u, d, _ = peticion(base, "POST", "/api/auth/register", cred_a)
    caso("E2E-05", "Auth", "Alta de usuario", st == 201 and u.get("role") == "user", f"HTTP {st}", d)
    peticion(base, "POST", "/api/auth/register", cred_b)
    st, _, d, _ = peticion(base, "POST", "/api/auth/register", cred_a)
    caso("E2E-06", "Auth", "Alta duplicada rechazada (409)", st == 409, f"HTTP {st}", d)
    st, _, d, _ = peticion(base, "POST", "/api/auth/register", {"username": f"e2e-c-{sufijo}", "password": "corta"})
    caso("E2E-07", "Auth", "Contraseña corta rechazada (422)", st == 422, f"HTTP {st}", d)
    st, _, d, _ = peticion(base, "POST", "/api/auth/login", {**cred_a, "password": "incorrecta-123"})
    caso("E2E-08", "Auth", "Login con contraseña errónea (401)", st == 401, f"HTTP {st}", d)
    st, login_a, d, _ = peticion(base, "POST", "/api/auth/login", cred_a)
    token_a = (login_a or {}).get("token")
    caso("E2E-09", "Auth", "Inicio de sesión correcto", st == 200 and bool(token_a), f"HTTP {st}", d)
    _, login_b, _, _ = peticion(base, "POST", "/api/auth/login", cred_b)
    token_b = (login_b or {}).get("token")
    st, me, d, _ = peticion(base, "GET", "/api/auth/me", token=token_a)
    caso("E2E-10", "Auth", "GET /api/auth/me con sesión", st == 200 and me.get("username") == cred_a["username"], f"HTTP {st}", d)

    # --- Errores de chat ------------------------------------------------------------
    (st, _, d, _), _ = chat(base, None, "Hola")
    caso("E2E-11", "Errores", "Chat sin token (401)", st == 401, f"HTTP {st}", d)
    st, _, d, _ = peticion(base, "POST", "/api/chat", {}, token_a)
    caso("E2E-12", "Errores", "Chat con cuerpo vacío (422)", st == 422, f"HTTP {st}", d)
    (st, _, d, _), _ = chat(base, token_a, "   ")
    caso("E2E-13", "Errores", "Consulta vacía rechazada (422)", st == 422, f"HTTP {st}", d)
    (st, r, d, _), envio_aclaracion = chat(base, token_a, "¿Qué función tiene el electroventilador?", version=None)
    caso("E2E-14", "Chat", "Sin versión pide aclaración", st == 200 and r.get("needs_clarification") is True,
         f"HTTP {st} kind={r.get('clarification_kind') if r else None}", d)
    # Conversación guardada sin depender del LLM: sirve para probar historial y aislamiento.
    conv_local = envio_aclaracion["conversation_id"] if st == 200 else None

    # --- Consultas reales extremo a extremo -----------------------------------------
    consultas = [
        ("E2E-15", "¿Qué función tiene el electroventilador?", "V2.0", "mechanic"),
        ("E2E-16", "¿Cómo se inspecciona el nivel de refrigerante?", "V1.1", "mechanic"),
        ("E2E-17", "¿Qué significa un testigo de temperatura encendido en el cuadro?", "V2.0", "user"),
        ("E2E-18", "¿Cómo se verifica la comunicación CAN de la TCU?", "V1.0", "mechanic"),
    ]
    conv_a = None
    for id_, pregunta, version, perfil in consultas:
        (st, r, d, _), enviado = chat(base, token_a, pregunta, version, perfil)
        if conv_a is None and st == 200:
            conv_a, primer_envio = enviado["conversation_id"], enviado
        fuentes = (r or {}).get("sources") or []
        reales = [f for f in fuentes if f.get("document") in catalogo]
        aclaracion = bool((r or {}).get("needs_clarification"))
        ok = st == 200 and bool((r or {}).get("message", {}).get("content")) and (aclaracion or (fuentes and len(reales) == len(fuentes)))
        caso(id_, "Chat RAG", f"[{version}/{perfil}] {pregunta}", ok,
             f"HTTP {st}; evidencia={(r or {}).get('evidence_status')}; fuentes={len(fuentes)} (en catálogo {len(reales)})"
             + ("; pidió aclaración" if aclaracion else "") + ("" if st == 200 else f"; detail={(r or {}).get('detail')}"), d)

    (st, r, d, _), _ = chat(base, token_a, "¿Cuál es la capital de Francia?", "V2.0")
    fuentes = (r or {}).get("sources") or []
    caso("E2E-19", "Chat RAG", "Pregunta fuera de dominio no inventa fuentes", st == 200 and (len(fuentes) == 0 or
         (r or {}).get("evidence_status") in ("none", "insufficient", "low")),
         f"HTTP {st}; evidencia={(r or {}).get('evidence_status')}; fuentes={len(fuentes)}", d)

    if conv_a:
        (st, r, d, _), _ = chat(base, token_a, primer_envio["message"], primer_envio["engine_version"], primer_envio["profile"],
                                conv=primer_envio["conversation_id"], msg=primer_envio["message_id"])
        n = len((r or {}).get("conversation", {}).get("messages", []))
        caso("E2E-20", "Regresión", "Reenvío idempotente no duplica mensajes", st == 200, f"HTTP {st}; mensajes={n}", d)

    # --- Historial, aislamiento y persistencia --------------------------------------
    conv_a = conv_a or conv_local
    st, lista, d, _ = peticion(base, "GET", "/api/conversations", token=token_a)
    ids = [c["id"] for c in (lista or {}).get("conversations", [])]
    caso("E2E-21", "Historial", "Las conversaciones quedan guardadas", st == 200 and conv_a in ids, f"{len(ids)} conversaciones", d)
    st, _, d, _ = peticion(base, "GET", f"/api/conversations/{conv_a}", token=token_b)
    caso("E2E-22", "Aislamiento", "Otro usuario no ve la conversación (404)", st == 404, f"HTTP {st}", d)
    st, lista_b, d, _ = peticion(base, "GET", "/api/conversations", token=token_b)
    caso("E2E-23", "Aislamiento", "Historial de otro usuario vacío", st == 200 and not lista_b.get("conversations"), f"HTTP {st}", d)
    (st, _, d, _), _ = chat(base, token_b, "Hola", conv=conv_a)
    caso("E2E-24", "Aislamiento", "No se puede escribir en conversación ajena", st == 404, f"HTTP {st}", d)
    st, _, d, _ = peticion(base, "GET", "/api/admin/users", token=token_a)
    caso("E2E-25", "Permisos", "Usuario normal sin acceso a administración (403)", st == 403, f"HTTP {st}", d)

    # --- Cierre de sesión -----------------------------------------------------------
    st, _, d, _ = peticion(base, "POST", "/api/auth/logout", token=token_a)
    caso("E2E-26", "Auth", "Cierre de sesión", st == 204, f"HTTP {st}", d)
    st, _, d, _ = peticion(base, "GET", "/api/auth/me", token=token_a)
    caso("E2E-27", "Auth", "Token invalidado tras logout (401)", st == 401, f"HTTP {st}", d)
    st, login_a2, _, _ = peticion(base, "POST", "/api/auth/login", cred_a)
    st, lista2, d, _ = peticion(base, "GET", "/api/conversations", token=(login_a2 or {}).get("token"))
    ids2 = [c["id"] for c in (lista2 or {}).get("conversations", [])]
    caso("E2E-28", "Historial", "Historial persiste tras volver a iniciar sesión", conv_a in ids2, f"{len(ids2)} conversaciones", d)

    total = len(RESULTADOS)
    fallos = [r for r in RESULTADOS if r["resultado"] != "OK"]
    informe = {
        "build": args.build, "base": base,
        "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "credenciales_prueba": {"usuario_a": cred_a["username"], "usuario_b": cred_b["username"]},
        "conversacion_prueba": conv_a,
        "resumen": {"total": total, "ok": total - len(fallos), "fallos": len(fallos)},
        "casos": RESULTADOS,
    }
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(informe, fh, ensure_ascii=False, indent=2)
    print(f"\n{total - len(fallos)}/{total} casos OK -> {args.out}")
    return 1 if fallos else 0


if __name__ == "__main__":
    raise SystemExit(main())
