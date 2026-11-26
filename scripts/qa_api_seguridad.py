"""Pruebas de seguridad y QA contra la API corriendo (black box).

Usa los usuarios y datos semilla de la suite e2e (frontend/e2e/global-setup.ts),
asi que primero corre Playwright al menos una vez contra el mismo backend.
Modifica creditos semilla E2E y crea uno de prueba que desactiva al final;
volver a correr la suite e2e los deja como estaban.

    python scripts/qa_api_seguridad.py            # API en http://localhost:8000
    QA_API_URL=http://localhost:8010 python scripts/qa_api_seguridad.py

Termina con codigo 1 si alguna verificacion falla.
"""
import os
import base64
import json
import urllib.error
import urllib.parse
import urllib.request

API = os.environ.get("QA_API_URL", "http://localhost:8000").rstrip("/") + "/api/v1"
RES = []


def call(method, path, token=None, body=None, headers=None, raw=False):
    h = {"Content-Type": "application/json"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    h.update(headers or {})
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req) as r:
            content = r.read()
            return r.status, (content if raw else json.loads(content or b"null")), {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        content = e.read()
        try:
            content = json.loads(content)
        except Exception:
            content = content[:300]
        return e.code, content, {k.lower(): v for k, v in e.headers.items()}


def check(name, ok, detail=""):
    RES.append((ok, name, detail))
    print(("PASS " if ok else "FAIL ") + name + ((" -> " + str(detail)[:300]) if not ok else ""))


def login(correo, pwd):
    s, b, _ = call("POST", "/auth/login", body={"correo": correo, "contrasena": pwd})
    assert s == 200, (s, b)
    return b["access_token"]


ADM = login("admin.e2e@crediconfiemos.com", "AdminE2E2026*")
ASE = login("asesora.e2e@crediconfiemos.com", "AsesoraE2E2026*")


def credito_por_libranza(lib):
    s, b, _ = call("GET", f"/creditos/?texto={lib}&limit=5", ADM)
    return next(c for c in b if c["nro_libranza"] == lib)


c1 = credito_por_libranza("E2E-LIB-001")  # oficina 1 (asesora)
c2 = credito_por_libranza("E2E-LIB-002")  # oficina 2 (ajena)

# ---- IDOR entre oficinas
s, b, _ = call("GET", f"/creditos/{c2['id']}", ASE); check("asesora no lee credito de otra oficina", s == 404, (s, b))
s, b, _ = call("GET", f"/creditos/{c2['id']}/historial", ASE); check("asesora no lee historial ajeno", s == 404, (s, b))
s, b, _ = call("PATCH", f"/creditos/{c2['id']}", ASE, {"observaciones": "hack"}); check("asesora no edita credito ajeno", s == 404, (s, b))
s, b, _ = call("PATCH", f"/creditos/{c2['id']}/estado", ASE, {"estado_nuevo": "Visado"}); check("asesora no cambia estado ajeno", s == 404, (s, b))
s, b, _ = call("PATCH", f"/creditos/{c2['id']}/observaciones", ASE, {"observaciones": "x"}); check("asesora no edita observaciones ajenas", s == 404, (s, b))
s, b, _ = call("DELETE", f"/creditos/{c1['id']}", ASE); check("asesora no desactiva creditos", s == 403, (s, b))
s, b, h = call("GET", "/creditos/?oficina_id=2&limit=100", ASE, headers={"X-Oficina-Activa": "2"})
check("listado ignora oficina_id/X-Oficina-Activa de asesora", s == 200 and all(c["oficina_id"] == 1 for c in b), [c["oficina_id"] for c in b] if isinstance(b, list) else b)
s, b, _ = call("GET", f"/creditos/?pensionado_id={c2['pensionado_id']}&limit=100", ASE)
check("listado por pensionado ajeno no filtra", s == 200 and not any(c["id"] == c2["id"] for c in b), (s, b))
s, b, _ = call("GET", f"/documentos/?credito_id={c2['id']}", ASE); check("documentos de credito ajeno ocultos", s == 404 or b == [], (s, b))
s, b, _ = call("GET", f"/pensionados/{c2['pensionado_id']}", ASE); check("pensionado ajeno no se lee", s in (403, 404), (s, b))
s, b, _ = call("GET", "/pensionados/buscar/documento/880001002", ASE)
check("lookup de cedula ajena no expone contacto", s == 200 and set(b["pensionado"]) == {"id", "documento", "nombre_completo"}, b)
s, b, _ = call("GET", "/reportes/creditos/exportar.xlsx?oficina_id=2", ASE, raw=True)
check("export xlsx de asesora responde", s == 200, s)
s, b, _ = call("GET", "/notificaciones/?oficina_id=2", ASE)
check("notificaciones de otra oficina ocultas", s == 200 and all(n.get("oficina_id") in (1, None) for n in b["items"]), b)
for p in ["/usuarios/", "/logs/"]:
    s, b, _ = call("GET", p, ASE); check(f"asesora sin acceso a {p}", s == 403, s)
s, b, _ = call("POST", "/oficinas/", ASE, {"nombre": "x"}); check("asesora no crea oficinas", s == 403, s)
s, b, _ = call("PATCH", "/cooperativas/1", ASE, {"nombre": "x"}); check("asesora no edita cooperativas", s == 403, s)

# ---- crear credito suplantando oficina/asesor
s, admin_list, _ = call("GET", "/usuarios/", ADM)
admin_id = next(u["id"] for u in admin_list if u["correo"].startswith("admin.e2e"))
base = {"pensionado_id": c1["pensionado_id"], "cooperativa_id": c1["cooperativa_id"], "pagaduria_id": c1["pagaduria_id"],
        "monto_solicitado": 1000000, "plazo": 24, "tipo_credito": "NUEVO", "nro_libranza": "QA-PROBE"}
s, b, _ = call("POST", "/creditos/", ASE, {**base, "asesor_id": c1["asesor_id"], "oficina_id": 2})
check("asesora no crea credito en otra oficina", s >= 400 or b.get("oficina_id") == 1, (s, b))
if s < 300:
    call("DELETE", f"/creditos/{b['id']}", ADM)
s, b, _ = call("POST", "/creditos/", ASE, {**base, "asesor_id": admin_id, "oficina_id": 1})
check("asesora no crea credito a nombre de otro asesor", s >= 400 or b.get("asesor_id") == c1["asesor_id"], (s, b))
if s < 300:
    call("DELETE", f"/creditos/{b['id']}", ADM)

# ---- mass assignment
s, b, _ = call("PATCH", f"/creditos/{c1['id']}", ASE, {"estado": "Aprobado", "oficina_id": 2, "asesor_id": admin_id, "is_active": False})
s2, after, _ = call("GET", f"/creditos/{c1['id']}", ADM)
check("PATCH ignora estado/oficina/asesor/is_active", after["estado"] == c1["estado"] and after["oficina_id"] == 1 and after["is_active"], (s, after["estado"], after["oficina_id"]))

# ---- valores extremos (no debe dar 500)
for campo, val in [("monto_solicitado", 10**13), ("plazo", 10**10), ("monto_aprobado", 10**13), ("valor_cuota", 10**13), ("nro_libranza", "x" * 500), ("observaciones", "x" * 20000)]:
    s, b, _ = call("PATCH", f"/creditos/{c1['id']}", ADM, {campo: val})
    check(f"valor extremo {campo} no da 500", s != 500, (s, b))
call("PATCH", f"/creditos/{c1['id']}", ADM, {"monto_solicitado": 2500000, "plazo": 24, "observaciones": "Credito semilla E2E", "nro_libranza": "E2E-LIB-001"})
for q in ["' OR 1=1--", "%", "_", "\\"]:
    s, b, _ = call("GET", "/creditos/?texto=" + urllib.parse.quote(q), ASE)
    check(f"busqueda con {q!r} no da 500", s != 500, (s, b))
s, b, _ = call("GET", "/creditos/?limit=100000", ASE); check("limit enorme rechazado", s == 422, s)
s, b, h = call("GET", "/creditos/?estado=Devuelto%20por%20correccion&limit=100", ADM)
check("conteo de 'Devuelto por correccion' coherente", int(h.get("x-total-count", -1)) == len(b), (h.get("x-total-count"), len(b)))

# ---- JWT
hdr = base64.urlsafe_b64encode(b'{"alg":"none","typ":"JWT"}').rstrip(b"=").decode()
pl = base64.urlsafe_b64encode(json.dumps({"sub": str(admin_id)}).encode()).rstrip(b"=").decode()
s, b, _ = call("GET", "/usuarios/", f"{hdr}.{pl}.")
check("token alg=none rechazado", s == 401, s)
parts = ASE.split(".")
claims = json.loads(base64.urlsafe_b64decode(parts[1] + "=="))
claims["sub"] = str(admin_id)
forged = parts[0] + "." + base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode() + "." + parts[2]
s, b, _ = call("GET", "/usuarios/", forged); check("token con sub alterado rechazado", s == 401, s)
s, b, _ = call("GET", "/creditos/"); check("sin token rechazado", s in (401, 403), s)
s1, b1, _ = call("POST", "/auth/login", body={"correo": "asesora.e2e@crediconfiemos.com", "contrasena": "mala"})
s2, b2, _ = call("POST", "/auth/login", body={"correo": "noexiste@x.com", "contrasena": "mala"})
check("login no revela si el correo existe", (s1, b1) == (s2, b2), ((s1, b1), (s2, b2)))
ASE = login("asesora.e2e@crediconfiemos.com", "AsesoraE2E2026*")  # reinicia intentos fallidos

# ---- flujo Visado
s, b, _ = call("PATCH", f"/creditos/{c1['id']}/estado", ASE, {"estado_nuevo": "Visado"}); check("Prospecto -> Visado", s == 200 and b["estado"] == "Visado", (s, b))
s, b, _ = call("PATCH", f"/creditos/{c1['id']}/estado", ASE, {"estado_nuevo": "Enviado a cooperativa"}); check("Visado -> Enviado bloqueado", s == 400, (s, b))
s, b, _ = call("PATCH", f"/creditos/{c1['id']}/estado", ASE, {"estado_nuevo": "Finalizado", "motivo_finalizacion": "OTRO"}); check("Visado -> Finalizado bloqueado", s == 400, (s, b))
s, b, _ = call("PATCH", f"/creditos/{c1['id']}/estado", ASE, {"estado_nuevo": "Devuelto por corrección"}); check("Visado -> Devuelto", s == 200, (s, b))
s, b, _ = call("PATCH", f"/creditos/{c1['id']}/estado", ASE, {"estado_nuevo": "Visado"}); check("Devuelto -> Visado", s == 200, (s, b))
s, b, h = call("GET", "/creditos/?estado=Visado&limit=100", ASE)
check("filtro estado=Visado lista y cuenta", s == 200 and any(c["id"] == c1["id"] for c in b) and int(h["x-total-count"]) == len(b), (s, h.get("x-total-count"), len(b) if isinstance(b, list) else b))
s, b, _ = call("PATCH", f"/creditos/{c1['id']}/estado", ASE, {"estado_nuevo": "Aprobado", "monto_aprobado": 2500000, "fecha_desembolso": "2025-06-01", "fecha_fin_estimada": "2027-06-01", "plazo_aprobado": 24})
check("Visado -> Aprobado", s == 200 and b["estado"] == "Aprobado", (s, b))

# ---- refinanciacion aprobada editable (punto 3)
s, ref, _ = call("POST", "/creditos/", ADM, {**base, "asesor_id": c1["asesor_id"], "oficina_id": 1, "tipo_credito": "REFINANCIACION", "credito_refinanciado_id": c1["id"], "nro_libranza": "QA-REFI"})
print("   crear refinanciacion ->", s, ref if s >= 300 else ref["id"])
if s < 300:
    s, ant, _ = call("GET", f"/creditos/{c1['id']}", ADM); check("credito anterior queda Finalizado", ant["estado"] == "Finalizado", ant["estado"])
    call("PATCH", f"/creditos/{ref['id']}/estado", ADM, {"estado_nuevo": "Visado"})
    s, b, _ = call("PATCH", f"/creditos/{ref['id']}/estado", ADM, {"estado_nuevo": "Aprobado", "monto_aprobado": 7000000, "fecha_desembolso": "2026-11-01", "fecha_fin_estimada": "2028-11-01", "plazo_aprobado": 24})
    check("aprobar refinanciacion", s == 200, (s, b))
    payload = {"cooperativa_id": base["cooperativa_id"], "monto_solicitado": 1000000, "monto_aprobado": 6000000, "plazo": 24, "plazo_aprobado": 24,
               "tipo_credito": "REFINANCIACION", "nro_libranza": "QA-REFI", "observaciones": None, "motivo_finalizacion": None,
               "valor_cuota": None, "entidad_financiera_origen": None}
    s, b, _ = call("PATCH", f"/creditos/{ref['id']}", ASE, payload)
    check("corregir monto de refinanciacion aprobada (payload del front)", s == 200 and b["monto_aprobado"] == 6000000 and b["credito_refinanciado_id"] == c1["id"], (s, b))
    s, b, _ = call("PATCH", f"/creditos/{ref['id']}", ASE, {**payload, "tipo_credito": "NUEVO"})
    s, b, _ = call("PATCH", f"/creditos/{ref['id']}", ASE, {"monto_aprobado": 600000000})
    check("monto aprobado sobre maximo de cooperativa bloqueado", s == 400, (s, b))
    check("cambiar tipo de refinanciacion aprobada bloqueado", s == 400, (s, b))
    s, b, _ = call("PATCH", f"/creditos/{ref['id']}", ASE, {"credito_refinanciado_id": None})
    check("no se puede desvincular via credito_refinanciado_id", s == 400, (s, b))
    call("DELETE", f"/creditos/{ref['id']}", ADM)

print()
print(f"{sum(1 for r in RES if r[0])}/{len(RES)} pasaron")
raise SystemExit(0 if all(r[0] for r in RES) else 1)
