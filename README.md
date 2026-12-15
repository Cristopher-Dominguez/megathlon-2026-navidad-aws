# 🎄 Operación Navidad en la Nube — MEGATHLON 2026 (UCSG)

Solución cloud _serverless_ en **AWS** para gestionar las 1,000 solicitudes navideñas del Taller del Polo Norte, detectar sabotajes en tiempo real, bloquear ataques reincidentes y restablecer la integridad de los datos sin reconstrucción manual.

## 🌐 Aplicación Desplegada

- **URL Pública (Amazon S3 Static Website):** `http://web-navidad-ucsg-2026.s3-website-us-east-1.amazonaws.com/`

---

## 🏗️ Arquitectura Cloud en AWS

```text
[Frontend Web (S3 Static Hosting)]
        │  HTTP / Fetch JSON
        ▼
[AWS Lambda: ApiOperacionesNavidad] ◄────► [Amazon S3: Bóveda Versionada + SHA-256]
        │  CRUD / Ataque Aleatorio / Bloqueo 403 / Restauración
        ▼
[Amazon DynamoDB: SolicitudesNavidad] (PITR + Backup + Streams)
        │  DynamoDB Streams (New & Old Images)
        ▼
[AWS Lambda: GuardianGrinch] ──► [DynamoDB: AuditoriaGrinch (Logs + Escudo)] + [Amazon SNS: AlertasGrinch]
```

### Servicios Implementados (Arquitectura Serverless)

- **Amazon DynamoDB (`SolicitudesNavidad` y `AuditoriaGrinch`):** Base de datos NoSQL principal con **Point-in-Time Recovery (PITR)**, copias bajo demanda y **DynamoDB Streams** habilitados, más una tabla forense para bitácora de incidentes y estado del escudo preventivo.
- **Amazon S3 — Bóveda Privada (`boveda-navidad-ucsg-2026`):** Bucket privado con **Control de Versiones** que resguarda `dataset_navidad_2026.csv` y su firma maestra **SHA-256** (`7ec35ff80d977ab42aa9d8abf35a23957fad658551f02b17c18eddb1a1581f46`).
- **AWS Lambda (`ApiOperacionesNavidad`):** Backend en Python (`boto3`) con **Function URL** para CRUD web, validación SHA-256 en vivo, ataques aleatorios de distintos perfiles del Grinch, bloqueo de reincidencias (`HTTP 403`) y recuperación desde S3 en menos de 2 segundos.
- **Un Paso por Delante del Grinch (`Streams` + `GuardianGrinch` + `Amazon SNS`):** Detector reactivo que captura eliminaciones (`REMOVE`) y alteraciones (`MODIFY`), registra evidencia forense, arma automáticamente el **Escudo Anti-Reincidencia** y envía alertas inmediatas por correo vía **Amazon SNS**.
- **Amazon S3 — Hosting Web (`web-navidad-ucsg-2026`):** Alojamiento estático de la interfaz de monitoreo y control.

---

## 📁 Estructura del Repositorio

```text
megathlon-2026-navidad-aws/
├── frontend/
│   ├── index.html          # Interfaz navideña, controles de defensa y paneles forenses
│   ├── styles.css          # Estilos visuales y estados de alerta/escudo
│   └── app.js              # Consumo de Lambda Function URL, filtros y reinicio de demo
├── backend/
│   ├── api_operaciones.py  # Lambda CRUD, SHA-256, ataque aleatorio, bloqueo 403 y recuperación
│   └── guardian_grinch.py  # Lambda reactiva a Streams + activación de escudo + SNS
├── scripts/
│   ├── cargar_csv.py       # Carga inicial en lote a DynamoDB
│   └── dataset_navidad_2026.csv
└── README.md
```

---

## 🛡️ Flujo de Defensa Autónoma y Demostración

1. **Verificación Continua:** Cada consulta ordena los registros por `id_solicitud`, recalcula el hash **SHA-256** y lo valida contra la firma maestra en S3 (`INTEGRIDAD VERIFICADA 100%`).
2. **Primer Ataque (`😈 Simular Ataque del Grinch`):** Un perfil aleatorio del Grinch altera entre 10 y 20 regalos a `"Carbón"` y elimina entre 5 y 12 registros al azar. `GuardianGrinch` registra la evidencia, envía la alerta por **SNS** y **arma automáticamente el Escudo Preventivo**.
3. **Recuperación Automatizada (`✨ Restaurar Operación Navideña`):** Lee la versión íntegra en S3 Versionado, depura registros apócrifos y restablece en lote los 1,000 registros originales verificando el SHA-256 al 100 %, manteniendo el escudo activo.
4. **Bloqueo ante Reincidencia:** Si el Grinch intenta atacar nuevamente, `ApiOperacionesNavidad` repele la petición (`HTTP 403`), registra el bloqueo en la bitácora y protege los 1,000 registros intactos (incluye botón `🧹 Reiniciar Escenario` para demostraciones).

---

## 👥 Integrantes del Equipo Verde - IA Lovers.

- Cristopher Domínguez
- Pedro Bravo
