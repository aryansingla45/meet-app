# Meet infrastructure blueprints

These are **sketches** for production — not a full 1M-user platform. App code already supports split workers, rate limits, and S3 hooks; you provision managed Postgres, Redis, Kafka (optional), and the cluster.

## Kubernetes

Build images from `backend/Dockerfile` (API + worker) and `apps/web/Dockerfile`.

```bash
docker build -t meet/api:latest backend
docker build -t meet/web:latest apps/web

kubectl create secret generic meet-secrets \
  --from-literal=database-url='postgresql://...' \
  --from-literal=redis-url='redis://...' \
  --from-literal=jwt-secret='...'

kubectl apply -f infrastructure/kubernetes/meet.yaml
```

Recommended process layout:

| Deployment | Command / settings |
|------------|--------------------|
| API | `uvicorn` with `RUN_WORKERS=false` |
| Sync worker | `arq app.workers.sync_worker.WorkerSettings` |
| Bots worker | `arq app.workers.bots_worker.WorkerSettings` |
| Notifications | `arq app.workers.notifications_worker.WorkerSettings` |

Expose a **public HTTPS** `API_URL` for Google/Outlook calendar webhooks and Recall callbacks.

## Terraform

ECR repositories blueprint:

```bash
cd infrastructure/terraform
terraform init
terraform plan
```

## Monitoring

- Prometheus scrape: `GET /api/v1/metrics`
- Optional ServiceMonitor: `infrastructure/monitoring/servicemonitor.yaml`

## Infra checklist (you own)

- [ ] Managed Postgres (with **pgvector**) + backups  
- [ ] Managed Redis (Cluster when needed)  
- [ ] Kafka / equivalent only if arq+Redis is not enough  
- [ ] S3 (or compatible) for bot recordings  
- [ ] Secrets manager, TLS, edge rate limits / WAF  
- [ ] APM (Sentry / Datadog / Azure Monitor)  

See root [`PRODUCT_STATUS.md`](../PRODUCT_STATUS.md) for scale gaps.
