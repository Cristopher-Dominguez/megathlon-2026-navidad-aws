import os
import csv
import io
import json
import time
import hashlib
from decimal import Decimal
import boto3
from botocore.exceptions import ClientError

REGION = "us-east-1"
TABLE_NAME = os.environ.get("TABLE_NAME", "SolicitudesNavidad")
AUDIT_TABLE = os.environ.get("AUDIT_TABLE", "AuditoriaGrinch")
BUCKET_NAME = os.environ.get("BUCKET_NAME", "")
MASTER_HASH = os.environ.get(
    "MASTER_HASH",
    "7ec35ff80d977ab42aa9d8abf35a23957fad658551f02b17c18eddb1a1581f46",
)
CSV_KEY = "dataset_navidad_2026.csv"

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
    """Lee el CSV original desde S3; si existe un Delete Marker, recupera la versión válida."""
    try:
        obj = s3.get_object(Bucket=BUCKET_NAME, Key=CSV_KEY)
    except ClientError:
        versions = s3.list_object_versions(Bucket=BUCKET_NAME, Prefix=CSV_KEY).get("Versions", [])
        latest_valid = next((v for v in versions if v.get("IsLatest")), versions[0])
        obj = s3.get_object(Bucket=BUCKET_NAME, Key=CSV_KEY, VersionId=latest_valid["VersionId"])

    content = obj["Body"].read().decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(content))
    return [normalize_item(row) for row in reader]


def handle_get_registros():
    raw_items = scan_all(table)
    current_hash, ordered_items = compute_sha256(raw_items)
    integridad_ok = current_hash == MASTER_HASH

    modificados = []
    eliminados = []

    if not integridad_ok and BUCKET_NAME:
        baseline = read_baseline_from_s3()
        baseline_map = {b["id_solicitud"]: b for b in baseline}
        current_map = {c["id_solicitud"]: c for c in ordered_items}

        for req_id, orig in baseline_map.items():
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

    audit_items = scan_all(audit_table)
    audit_sorted = sorted(audit_items, key=lambda x: str(x.get("timestamp", "")), reverse=True)[:15]

    return response(200, {
        "integridad_ok": integridad_ok,
        "hash_actual": current_hash,
        "hash_maestro": MASTER_HASH,
        "total_actual": len(ordered_items),
        "total_esperado": 1000,
        "modificados_count": len(modificados),
        "eliminados_count": len(eliminados),
        "modificados": modificados,
        "eliminados": eliminados,
        "estadisticas_estado": estados,
        "auditoria": audit_sorted,
        "registros": ordered_items,
    })


def handle_upsert(body):
    item = normalize_item(body)
    if not item["id_solicitud"]:
        return response(400, {"error": "Falta id_solicitud"})
    table.put_item(Item=item)
    return response(200, {"mensaje": f"Registro {item['id_solicitud']} guardado", "registro": item})


def handle_simular_grinch():
    """Modifica 15 registros a 'Carbón' y elimina 10 registros para probar el incidente en vivo."""
    mod_ids = [f"NAV-{i:04d}" for i in range(1, 16)]
    del_ids = [f"NAV-{i:04d}" for i in range(16, 26)]

    for req_id in mod_ids:
        table.update_item(
            Key={"id_solicitud": req_id},
            UpdateExpression="SET regalo = :r, estado_entrega = :e",
            ExpressionAttributeValues={":r": "Carbón", ":e": "Saboteado"},
        )

    for req_id in del_ids:
        table.delete_item(Key={"id_solicitud": req_id})

    return response(200, {
        "mensaje": "Ataque del Grinch ejecutado: 15 registros alterados y 10 eliminados.",
        "modificados": mod_ids,
        "eliminados": del_ids,
    })


def handle_recuperar():
    """Restaura los 1,000 registros originales desde S3 Versionado y verifica el SHA-256."""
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

    restored_items = scan_all(table)
    new_hash, _ = compute_sha256(restored_items)
    elapsed_ms = round((time.time() - t0) * 1000, 1)

    return response(200, {
        "mensaje": "Operación navideña restaurada automáticamente desde bóveda S3 versionada.",
        "registros_restaurados": len(restored_items),
        "tiempo_ms": elapsed_ms,
        "integridad_ok": new_hash == MASTER_HASH,
        "hash_verificado": new_hash,
    })


def lambda_handler(event, context):
    method = event.get("requestContext", {}).get("http", {}).get("method") or event.get("httpMethod", "GET")
    path = event.get("rawPath") or event.get("path", "/")

    if method == "OPTIONS":
        return response(200, {"ok": True})

    try:
        body = {}
        if event.get("body"):
            body = json.loads(event["body"])

        if path.endswith("/simular-grinch") and method == "POST":
            return handle_simular_grinch()
        if path.endswith("/recuperar") and method == "POST":
            return handle_recuperar()
        if method in ("POST", "PUT"):
            return handle_upsert(body)
        return handle_get_registros()
    except Exception as exc:
        return response(500, {"error": str(exc)})