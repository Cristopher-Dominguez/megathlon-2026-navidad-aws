import os
import json
import uuid
from datetime import datetime, timezone, timedelta
import boto3

REGION = "us-east-1"
AUDIT_TABLE = os.environ.get("AUDIT_TABLE", "AuditoriaGrinch")
SNS_TOPIC_ARN = os.environ.get("SNS_TOPIC_ARN", "")

dynamodb = boto3.resource("dynamodb", region_name=REGION)
sns = boto3.client("sns", region_name=REGION)
audit_table = dynamodb.Table(AUDIT_TABLE)

ECUADOR_TZ = timezone(timedelta(hours=-5))


def extract_str(image, field, default=""):
    if not image or field not in image:
        return default
    val = image[field]
    return str(val.get("S") or val.get("N") or default)


def lambda_handler(event, context):
    records = event.get("Records", [])
    sospechosos = []
    ahora = datetime.now(ECUADOR_TZ).strftime("%Y-%m-%d %H:%M:%S UTC-5")

    for rec in records:
        ev_name = rec.get("eventName")
        ddb = rec.get("dynamodb", {})
        old_img = ddb.get("OldImage", {})
        new_img = ddb.get("NewImage", {})
        req_id = extract_str(new_img or old_img, "id_solicitud", "DESCONOCIDO")

        if ev_name == "REMOVE":
            detalle = (
                f"ELIMINACIÓN detectada en {req_id} "
                f"(Niño: {extract_str(old_img, 'nombre')} {extract_str(old_img, 'apellido')}, "
                f"Regalo: {extract_str(old_img, 'regalo')})"
            )
            sospechosos.append(detalle)
            audit_table.put_item(Item={
                "id_evento": str(uuid.uuid4()),
                "timestamp": ahora,
                "tipo_evento": "ELIMINACION",
                "id_solicitud": req_id,
                "detalle": detalle,
            })

        elif ev_name == "MODIFY":
            regalo_antes = extract_str(old_img, "regalo")
            regalo_despues = extract_str(new_img, "regalo")
            estado_despues = extract_str(new_img, "estado_entrega")

            if regalo_despues.lower() in ("carbón", "carbon") or estado_despues == "Saboteado" or len(records) >= 3:
                detalle = (
                    f"MODIFICACIÓN SOSPECHOSA en {req_id}: "
                    f"'{regalo_antes}' -> '{regalo_despues}' (Estado: {estado_despues})"
                )
                sospechosos.append(detalle)
                audit_table.put_item(Item={
                    "id_evento": str(uuid.uuid4()),
                    "timestamp": ahora,
                    "tipo_evento": "MODIFICACION_INDEBIDA",
                    "id_solicitud": req_id,
                    "detalle": detalle,
                })

    if sospechosos and SNS_TOPIC_ARN:
        resumen = "\n".join(f"- {s}" for s in sospechosos[:15])
        mensaje = (
            f"ALERTA DE INTEGRIDAD - TALLER DEL POLO NORTE ({ahora})\n\n"
            f"Se han detectado {len(sospechosos)} operaciones críticas en SolicitudesNavidad:\n\n"
            f"{resumen}\n\n"
            f"Acción recomendada: Ejecutar restauración inmediata desde la consola web."
        )
        sns.publish(
            TopicArn=SNS_TOPIC_ARN,
            Subject=f"[ALERTA GRINCH] {len(sospechosos)} registros comprometidos en AWS",
            Message=mensaje,
        )

    return {"procesados": len(records), "alertas": len(sospechosos)}