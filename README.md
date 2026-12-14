# 🎄 Operación Navidad en la Nube — MEGATHLON 2026 (UCSG)

Solución cloud serverless desarrollada sobre **Amazon Web Services (AWS)** para gestionar las 1,000 solicitudes navideñas del Taller del Polo Norte, garantizar la integridad de los registros frente a modificaciones indebidas o eliminaciones maliciosas del Grinch y restablecer la operación sin reconstrucción manual.

## 🌐 Enlace de la Aplicación Desplegada
* **URL Pública:** `http://TU-BUCKET-WEB.s3-website-us-east-1.amazonaws.com`

---

## 🏗️ Arquitectura Cloud en AWS

```text
[Frontend Web (S3 Static Hosting)]
        │  HTTPS (Fetch JSON)
        ▼
[AWS Lambda: ApiOperacionesNavidad] ◄────► [Amazon S3 (Bóveda Versionada + Hash SHA-256)]
        │  CRUD / Simulación / Restauración
        ▼
[Amazon DynamoDB: SolicitudesNavidad] (PITR + On-Demand Backup)
        │  DynamoDB Streams (New & Old Images)
        ▼
[AWS Lambda: GuardianGrinch] ──► [Amazon DynamoDB: AuditoriaGrinch]
        │
        ▼
[Amazon SNS: AlertasGrinch] ──► Notificación por Correo en Tiempo Real