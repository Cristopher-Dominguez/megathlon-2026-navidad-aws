cat << 'EOF' > cargar_csv.py
import csv
import json
import hashlib
import boto3

TABLE_NAME = "SolicitudesNavidad"
REGION = "us-east-1"
CSV_FILE = "dataset_navidad_2026.csv"

dynamodb = boto3.resource("dynamodb", region_name=REGION)
table = dynamodb.Table(TABLE_NAME)

items = []
with open(CSV_FILE, mode="r", encoding="utf-8-sig") as f:
    reader = csv.DictReader(f)
    for row in reader:
        item = {
            "id_solicitud": row["id_solicitud"].strip(),
            "nombre": row["nombre"].strip(),
            "apellido": row["apellido"].strip(),
            "edad": int(row["edad"]),
            "pais": row["pais"].strip(),
            "ciudad": row["ciudad"].strip(),
            "regalo": row["regalo"].strip(),
            "cantidad": int(row["cantidad"]),
            "fecha_solicitud": row["fecha_solicitud"].strip(),
            "estado_entrega": row["estado_entrega"].strip(),
        }
        items.append(item)

with table.batch_writer(overwrite_by_pkeys=["id_solicitud"]) as batch:
    for item in items:
        batch.put_item(Item=item)

items_sorted = sorted(items, key=lambda x: x["id_solicitud"])
canonical_json = json.dumps(items_sorted, sort_keys=True, ensure_ascii=False)
sha256_original = hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()

print(f"Registros cargados exitosamente: {len(items_sorted)}")
print(f"Hash SHA-256 maestro de integridad: {sha256_original}")
EOF
#python3 cargar_csv.py