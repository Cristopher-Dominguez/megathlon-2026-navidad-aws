import os
import csv
import io
import json
import time
import uuid
import base64
import hashlib
import random
from datetime import datetime, timezone, timedelta
import boto3
from botocore.exceptions import ClientError

REGION = "us-east-1"
TABLE_NAME = os.environ.get("TABLE_NAME", "SolicitudesNavidad")
AUDIT_TABLE = os.environ.get("AUDIT_TABLE", "AuditoriaGrinch")
BUCKET_NAME = os.environ.get("BUCKET_NAME", "").strip()
MASTER_HASH = os.environ.get(
    "MASTER_HASH",
    "7ec35ff80d977ab42aa9d8abf35a23957fad658551f02b17c18eddb1a1581f46",
).strip()
CSV_KEY = "dataset_navidad_2026.csv"
NUEVAS_KEY = "nuevas_solicitudes.json"
NUEVAS_CONFIG_ID = "CONFIG_NUEVAS_SOLICITUDES"

dynamodb = boto3.resource("dynamodb", region_name=REGION)
s3 = boto3.client("s3", region_name=REGION)
table = dynamodb.Table(TABLE_NAME)
audit_table = dynamodb.Table(AUDIT_TABLE)

CORS_HEADERS = {
    "Content-Type": "application/json; charset=utf-8",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type,Authorization",
}


def hora_ecuador():
    tz_ec = timezone(timedelta(hours=-5))
    return datetime.now(tz_ec).strftime("%Y-%m-%d %H:%M:%S UTC-5")


def response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": CORS_HEADERS,
        "body": json.dumps(body, ensure_ascii=False),
    }


def normalize_item(item):
    return {
        "id_solicitud": str(item.get("id_solicitud", "")).strip(),
        "nombre": str(item.get("nombre", "")).strip(),
        "apellido": str(item.get("apellido", "")).strip(),
        "edad": int(item.get("edad", 0)),
        "pais": str(item.get("pais", "")).strip(),
        "ciudad": str(item.get("ciudad", "")).strip(),
        "regalo": str(item.get("regalo", "")).strip(),
        "cantidad": int(item.get("cantidad", 1)),
        "fecha_solicitud": str(item.get("fecha_solicitud", "")).strip(),
        "estado_entrega": str(item.get("estado_entrega", "Pendiente")).strip(),
    }


def compute_sha256(items):
    ordered = sorted([normalize_item(i) for i in items], key=lambda x: x["id_solicitud"])
    canonical = json.dumps(ordered, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest(), ordered


def scan_all(tbl):
    items = []
    resp = tbl.scan()
    items.extend(resp.get("Items", []))
    while "LastEvaluatedKey" in resp:
        resp = tbl.scan(ExclusiveStartKey=resp["LastEvaluatedKey"])
        items.extend(resp.get("Items", []))
    return items


def read_baseline_from_s3():
    """Lee el CSV original desde S3; si existe un Delete Marker, recupera la version valida."""
    if not BUCKET_NAME:
        return []
    try:
        obj = s3.get_object(Bucket=BUCKET_NAME, Key=CSV_KEY)
    except ClientError:
        versions = s3.list_object_versions(Bucket=BUCKET_NAME, Prefix=CSV_KEY).get("Versions", [])
        if not versions:
            return []
        latest_valid = next((v for v in versions if v.get("IsLatest")), versions[0])
        obj = s3.get_object(Bucket=BUCKET_NAME, Key=CSV_KEY, VersionId=latest_valid["VersionId"])

    content = obj["Body"].read().decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(content))
    return [normalize_item(row) for row in reader]


def get_nuevas_solicitudes():
    """Obtiene el diccionario de solicitudes agregadas mediante Nueva Solicitud."""
    nuevas_map = {}
    try:
        resp = audit_table.get_item(Key={"id_evento": NUEVAS_CONFIG_ID})
        raw_registros = resp.get("Item", {}).get("registros", {})
        if isinstance(raw_registros, dict):
            for req_id, data in raw_registros.items():
                norm = normalize_item(data)
                if norm["id_solicitud"]:
                    nuevas_map[req_id] = norm
            return nuevas_map
    except ClientError:
        pass

    if BUCKET_NAME:
        try:
            obj = s3.get_object(Bucket=BUCKET_NAME, Key=NUEVAS_KEY)
            lista = json.loads(obj["Body"].read().decode("utf-8"))
            for data in lista:
                norm = normalize_item(data)
                if norm["id_solicitud"]:
                    nuevas_map[norm["id_solicitud"]] = norm
        except ClientError:
            pass

    return nuevas_map


def save_nuevas_solicitudes(nuevas_map):
    """Persiste las solicitudes agregadas por el usuario para que sobrevivan a la restauracion."""
    clean_map = {k: normalize_item(v) for k, v in nuevas_map.items() if k}
    audit_table.put_item(Item={
        "id_evento": NUEVAS_CONFIG_ID,
        "timestamp": hora_ecuador(),
        "registros": clean_map,
    })
    if BUCKET_NAME:
        try:
            s3.put_object(
                Bucket=BUCKET_NAME,
                Key=NUEVAS_KEY,
                Body=json.dumps(list(clean_map.values()), ensure_ascii=False).encode("utf-8"),
                ContentType="application/json; charset=utf-8",
            )
        except ClientError:
            pass


def build_expected_dataset():
    """Combina el dataset base de S3 con las solicitudes creadas mediante Nueva Solicitud."""
    baseline = read_baseline_from_s3()
    nuevas_map = get_nuevas_solicitudes()

    if not baseline:
        return [], list(nuevas_map.values()), MASTER_HASH

    expected_map = {b["id_solicitud"]: b for b in baseline}
    for req_id, item in nuevas_map.items():
        if req_id not in expected_map:
            expected_map[req_id] = item

    expected_items = list(expected_map.values())
    if not nuevas_map:
        expected_hash = MASTER_HASH
    else:
        expected_hash, _ = compute_sha256(expected_items)

    return baseline, expected_items, expected_hash


def handle_get_registros():
    raw_items = scan_all(table)
    current_hash, ordered_items = compute_sha256(raw_items)
    _, expected_items, expected_hash = build_expected_dataset()

    integridad_ok = current_hash == expected_hash

    modificados = []
    eliminados = []

    if not integridad_ok and expected_items:
        expected_map = {b["id_solicitud"]: b for b in expected_items}
        current_map = {c["id_solicitud"]: c for c in ordered_items}

        for req_id, orig in expected_map.items():
            if req_id not in current_map:
                eliminados.append(orig)
            elif current_map[req_id] != orig:
                modificados.append({
                    "id_solicitud": req_id,
                    "nombre": f"{orig['nombre']} {orig['apellido']}",
                    "regalo_original": orig["regalo"],
                    "regalo_actual": current_map[req_id]["regalo"],
                    "estado_original": orig["estado_entrega"],
                    "estado_actual": current_map[req_id]["estado_entrega"],
                })

    estados = {}
    for it in ordered_items:
        est = it["estado_entrega"]
        estados[est] = estados.get(est, 0) + 1

    raw_audit = scan_all(audit_table)
    escudo_activo = False
    audit_clean = []
    for item in raw_audit:
        ev_id = str(item.get("id_evento", ""))
        if ev_id == "CONFIG_ESCUDO":
            escudo_activo = bool(item.get("activo", False))
        elif ev_id.startswith("CONFIG_"):
            continue
        else:
            audit_clean.append(item)

    audit_sorted = sorted(audit_clean, key=lambda x: str(x.get("timestamp", "")), reverse=True)[:25]
    total_esperado = len(expected_items) if expected_items else 1000

    return response(200, {
        "integridad_ok": integridad_ok,
        "escudo_activo": escudo_activo,
        "hash_actual": current_hash,
        "hash_maestro": expected_hash,
        "total_actual": len(ordered_items),
        "total_esperado": total_esperado,
        "modificados_count": len(modificados),
        "eliminados_count": len(eliminados),
        "modificados": modificados,
        "eliminados": eliminados,
        "estadisticas_estado": estados,
        "auditoria": audit_sorted,
        "registros": ordered_items,
    })


def handle_upsert(body):
    es_nueva = bool(body.get("es_nueva", False))
    item = normalize_item(body)
    if not item["id_solicitud"]:
        return response(400, {"error": "Falta id_solicitud"})
    if not item["nombre"] or not item["apellido"] or not item["regalo"]:
        return response(400, {"error": "Nombre, apellido y regalo son obligatorios"})

    table.put_item(Item=item)

    nuevas_map = get_nuevas_solicitudes()
    baseline = read_baseline_from_s3()
    baseline_ids = {b["id_solicitud"] for b in baseline}

    if es_nueva or item["id_solicitud"] not in baseline_ids or item["id_solicitud"] in nuevas_map:
        nuevas_map[item["id_solicitud"]] = item
        save_nuevas_solicitudes(nuevas_map)

    return response(200, {"mensaje": f"Registro {item['id_solicitud']} guardado", "registro": item})


def handle_delete(id_solicitud):
    req_id = str(id_solicitud or "").strip()
    if not req_id:
        return response(400, {"error": "Falta id_solicitud para eliminar"})

    table.delete_item(Key={"id_solicitud": req_id})

    nuevas_map = get_nuevas_solicitudes()
    if req_id in nuevas_map:
        del nuevas_map[req_id]
        save_nuevas_solicitudes(nuevas_map)

    return response(200, {"mensaje": f"Registro {req_id} eliminado de la tabla", "id_solicitud": req_id})


def handle_simular_grinch():
    """Ejecuta un ataque aleatorio la primera vez; bloquea reincidencias si el Escudo esta activo."""
    alias_grinch = random.choice(["Grinch-Shadow", "Grinch-ZeroDay", "Grinch-Botnet", "Grinch-Cipher"])
    escudo = audit_table.get_item(Key={"id_evento": "CONFIG_ESCUDO"}).get("Item", {})
    items = scan_all(table)

    if escudo.get("activo"):
        ts = hora_ecuador()
        detalle = f"BLOQUEO ACTIVO: Ataque de '{alias_grinch}' repelido automaticamente (0 registros afectados)."
        audit_table.put_item(Item={
            "id_evento": str(uuid.uuid4()),
            "timestamp": ts,
            "tipo_evento": "BLOQUEADO",
            "id_solicitud": "SISTEMA",
            "detalle": detalle,
        })
        return response(403, {
            "bloqueado": True,
            "escudo_activo": True,
            "atacante": alias_grinch,
            "mensaje": f"ATAQUE BLOQUEADO: El Escudo Preventivo detuvo a {alias_grinch}. Tus {len(items):,} registros siguen intactos.",
        })

    ids = [i["id_solicitud"] for i in items if i.get("id_solicitud")]
    cant_mod = min(random.randint(10, 20), len(ids))
    cant_del = min(random.randint(5, 12), max(0, len(ids) - cant_mod))

    elegidos = random.sample(ids, cant_mod + cant_del)
    mod_ids = elegidos[:cant_mod]
    del_ids = elegidos[cant_mod:]

    for req_id in mod_ids:
        table.update_item(
            Key={"id_solicitud": req_id},
            UpdateExpression="SET regalo = :r, estado_entrega = :e",
            ExpressionAttributeValues={":r": "Carbón", ":e": "Saboteado"},
        )

    for req_id in del_ids:
        table.delete_item(Key={"id_solicitud": req_id})

    return response(200, {
        "bloqueado": False,
        "atacante": alias_grinch,
        "mensaje": f"{alias_grinch} ataco al azar: {cant_mod} regalos cambiados a Carbon y {cant_del} eliminados.",
        "modificados": mod_ids,
        "eliminados": del_ids,
    })


def handle_recuperar():
    """Restaura los registros base desde S3 Versionado conservando los agregados por Nueva Solicitud."""
    t0 = time.time()
    _, expected_items, expected_hash = build_expected_dataset()
    expected_ids = {item["id_solicitud"] for item in expected_items}

    current_items = scan_all(table)
    extra_ids = [i["id_solicitud"] for i in current_items if i["id_solicitud"] not in expected_ids]

    with table.batch_writer(overwrite_by_pkeys=["id_solicitud"]) as batch:
        for extra_id in extra_ids:
            batch.delete_item(Key={"id_solicitud": extra_id})
        for orig in expected_items:
            batch.put_item(Item=orig)

    restored_items = scan_all(table)
    new_hash, _ = compute_sha256(restored_items)
    elapsed_ms = round((time.time() - t0) * 1000, 1)

    return response(200, {
        "mensaje": "Operacion navidena restaurada desde S3 conservando las nuevas solicitudes.",
        "registros_restaurados": len(restored_items),
        "tiempo_ms": elapsed_ms,
        "integridad_ok": new_hash == expected_hash,
        "hash_verificado": new_hash,
    })


def handle_reset_demo():
    """Restaura los 1,000 registros originales, limpia la bitacora y desarma el Escudo para iniciar la demo en cero."""
    t0 = time.time()
    baseline = read_baseline_from_s3()
    baseline_ids = {b["id_solicitud"] for b in baseline}

    current_items = scan_all(table)
    extra_ids = [i["id_solicitud"] for i in current_items if i["id_solicitud"] not in baseline_ids]

    with table.batch_writer(overwrite_by_pkeys=["id_solicitud"]) as batch:
        for extra_id in extra_ids:
            batch.delete_item(Key={"id_solicitud": extra_id})
        for orig in baseline:
            batch.put_item(Item=orig)

    time.sleep(2.0)

    audit_items = scan_all(audit_table)
    with audit_table.batch_writer() as batch:
        for it in audit_items:
            batch.delete_item(Key={"id_evento": it["id_evento"]})

    if BUCKET_NAME:
        try:
            s3.delete_object(Bucket=BUCKET_NAME, Key=NUEVAS_KEY)
        except ClientError:
            pass

    restored_items = scan_all(table)
    new_hash, _ = compute_sha256(restored_items)
    elapsed_ms = round((time.time() - t0) * 1000, 1)

    return response(200, {
        "mensaje": f"Escenario reiniciado: 1,000 registros integros, bitacora limpia y escudo desarmado ({elapsed_ms} ms).",
        "registros_restaurados": len(restored_items),
        "integridad_ok": new_hash == MASTER_HASH,
    })


def lambda_handler(event, context):
    method = event.get("requestContext", {}).get("http", {}).get("method") or event.get("httpMethod", "GET")
    path = event.get("rawPath") or event.get("path", "/")

    if method == "OPTIONS":
        return response(200, {"ok": True})

    try:
        body = {}
        if event.get("body"):
            raw_body = event["body"]
            if event.get("isBase64Encoded"):
                raw_body = base64.b64decode(raw_body).decode("utf-8")
            body = json.loads(raw_body)

        if path.endswith("/simular-grinch") and method == "POST":
            return handle_simular_grinch()
        if path.endswith("/recuperar") and method == "POST":
            return handle_recuperar()
        if path.endswith("/reset-demo") and method == "POST":
            return handle_reset_demo()
        if method == "DELETE":
            qs = event.get("queryStringParameters") or {}
            req_id = body.get("id_solicitud") or qs.get("id_solicitud", "")
            return handle_delete(req_id)
        if method in ("POST", "PUT"):
            return handle_upsert(body)
        return handle_get_registros()
    except Exception as exc:
        return response(500, {"error": str(exc)})