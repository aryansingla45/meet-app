# Meet infrastructure blueprints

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

API runs with `RUN_WORKERS=false`; calendar sync scales via `meet-worker` (`arq`).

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
