import json
import os
import uuid
from datetime import datetime, timezone, timedelta
import boto3

dynamodb = boto3.resource("dynamodb")
sns = boto3.client("sns")

audit_table = dynamodb.Table(os.environ["AUDIT_TABLE"])
SNS_TOPIC_ARN = os.environ["SNS_TOPIC_ARN"]

def hora_ecuador():
    tz_ec = timezone(timedelta(hours=-5))
    return datetime.now(tz_ec).strftime("%Y-%m-%d %H:%M:%S UTC-5")

def lambda_handler(event, context):
    records = event.get("Records", [])
    alertas = []
    ts = hora_ecuador()

    for rec in records:
        event_name = rec.get("eventName")
        old_img = rec.get("dynamodb", {}).get("OldImage", {})
        new_img = rec.get("dynamodb", {}).get("NewImage", {})

        if event_name == "REMOVE":
            id_sol = old_img.get("id_solicitud", {}).get("S", "DESCONOCIDO")
            nombre = old_img.get("nombre", {}).get("S", "")
            regalo = old_img.get("regalo", {}).get("S", "")
            detalle = f"ELIMINACIÓN DETECTADA en {id_sol} ({nombre} - Regalo: {regalo})"
            alertas.append(detalle)
            audit_table.put_item(Item={
                "id_evento": str(uuid.uuid4()),
                "timestamp": ts,
                "tipo_evento": "REMOVE",
                "id_solicitud": id_sol,
                "detalle": detalle
            })

        elif event_name == "MODIFY":
            id_sol = new_img.get("id_solicitud", {}).get("S", "DESCONOCIDO")
            regalo_antes = old_img.get("regalo", {}).get("S", "")
            regalo_despues = new_img.get("regalo", {}).get("S", "")
            estado_despues = new_img.get("estado_entrega", {}).get("S", "")

            if regalo_despues.lower() == "carbón" or estado_despues == "Saboteado":
                detalle = f"MODIFICACIÓN SOSPECHOSA en {id_sol}: '{regalo_antes}' -> '{regalo_despues}' (Estado: {estado_despues})"
                alertas.append(detalle)
                audit_table.put_item(Item={
                    "id_evento": str(uuid.uuid4()),
                    "timestamp": ts,
                    "tipo_evento": "MODIFY",
                    "id_solicitud": id_sol,
                    "detalle": detalle
                })

    if alertas:
        # Activa el Escudo Anti-Reincidencia en DynamoDB
        audit_table.put_item(Item={
            "id_evento": "CONFIG_ESCUDO",
            "activo": True,
            "timestamp": ts,
            "detalle": "Escudo armado automáticamente tras detectar sabotaje."
        })

        cuerpo = (
            f"🚨 ALERTA DE SEGURIDAD - TALLER DEL POLO NORTE ({ts})\n"
            f"Se detectaron {len(alertas)} operaciones maliciosas y se ARMÓ EL ESCUDO ANTI-REINCIDENCIA:\n\n"
            + "\n".join(f"- {a}" for a in alertas[:20])
        )
        sns.publish(
            TopicArn=SNS_TOPIC_ARN,
            Subject=f"[ALERTA GRINCH] {len(alertas)} registros comprometidos + Escudo Activado",
            Message=cuerpo
        )

    return {"statusCode": 200, "body": json.dumps({"alertas": len(alertas)})}