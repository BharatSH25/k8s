# Kubernetes YAML Explanation (`k8s/`)

This document explains all files inside the `k8s` folder and what each block does.

## 1) `k8s/00-namespace.yaml`

```yaml
apiVersion: v1
kind: Namespace
metadata:
  name: demo-ms
```

- Creates a namespace called `demo-ms`.
- Purpose:
  - Groups all resources of this demo in one logical scope.
  - Makes cleanup easy (`kubectl delete ns demo-ms`).
  - Avoids collisions with default namespace resources.

## 2) `k8s/01-config-secret.yaml`

This file contains two resources separated by `---`.

### A) ConfigMap: `app-config`

```yaml
kind: ConfigMap
metadata:
  name: app-config
  namespace: demo-ms
data:
  REDIS_URL: redis://redis:6379/0
  REDIS_CHANNEL: demo.events
```

- Stores non-sensitive configuration.
- `REDIS_URL`:
  - `redis` is the Kubernetes Service DNS name.
  - Port `6379` is Redis default.
  - `/0` is Redis DB index.
- `REDIS_CHANNEL`:
  - Pub/Sub channel name all services use.

### B) Secret: `postgres-secret`

```yaml
kind: Secret
metadata:
  name: postgres-secret
  namespace: demo-ms
type: Opaque
stringData:
  POSTGRES_DB: app_db
  POSTGRES_USER: app_user
  POSTGRES_PASSWORD: app_pass
  POSTGRES_DSN: postgresql://app_user:app_pass@postgres:5432/app_db
```

- Stores sensitive values (DB credentials and DSN).
- `stringData` lets you provide plain text; Kubernetes converts to base64 under `data`.
- `POSTGRES_DSN` uses service DNS name `postgres`.

## 3) `k8s/02-infra.yaml`

This file deploys infrastructure components: Redis and PostgreSQL.

### A) Redis Deployment + Service

- Deployment `redis`:
  - `replicas: 1` means one Redis pod.
  - Label `app: redis` is used for service selection.
  - Container image: `redis:7-alpine`.
  - Exposes container port `6379`.

- Service `redis`:
  - Stable in-cluster DNS name: `redis.demo-ms.svc.cluster.local` (short name `redis` works in same namespace).
  - Routes traffic to pods with label `app: redis`.
  - Forwards port `6379`.

### B) PostgreSQL Deployment + Service

- Deployment `postgres`:
  - `replicas: 1`.
  - Image: `postgres:16-alpine`.
  - Port: `5432`.
  - Env vars come from `postgres-secret`:
    - `POSTGRES_DB`
    - `POSTGRES_USER`
    - `POSTGRES_PASSWORD`
  - Mount path `/var/lib/postgresql/data` is where Postgres stores data.
  - Volume type is `emptyDir`, so data is ephemeral (deleted if pod is recreated).

- Service `postgres`:
  - DNS name `postgres`.
  - Routes to pods with `app: postgres`.
  - Exposes port `5432`.

## 4) `k8s/03-apps.yaml`

This file deploys application services: `service1`, `service2`, `service3`.
Each service has:
- One Deployment (runs pods)
- One Service (stable network endpoint)

### Common patterns used in all three Deployments

- `imagePullPolicy: IfNotPresent`
  - Use local image if already loaded (important for `kind load docker-image` workflow).
- `ports.containerPort: 8000`
  - App listens on FastAPI port 8000.
- `envFrom.configMapRef: app-config`
  - Injects `REDIS_URL` and `REDIS_CHANNEL`.
- Health probes:
  - `readinessProbe` on `/health`: pod receives traffic only when ready.
  - `livenessProbe` on `/health`: restarts container if unhealthy.

### A) `service1` (publisher API)

- Image: `local-ms/service1:dev`.
- Publishes incoming messages to Redis channel.
- Service `service1` exposes port `8000` in-cluster.

### B) `service2` (consumer + DB writer)

- Image: `local-ms/service2:dev`.
- Has extra env var from secret:
  - `POSTGRES_DSN` from `postgres-secret`.
- Subscribes to Redis channel and writes messages to Postgres.
- Service `service2` exposes port `8000` in-cluster.

### C) `service3` (consumer logger)

- Image: `local-ms/service3:dev`.
- Subscribes to Redis channel and logs messages only.
- Service `service3` exposes port `8000`.

## End-to-end runtime flow

1. Client calls `service1` (`POST /publish`).
2. `service1` publishes event to Redis channel `demo.events`.
3. Active subscribers (`service2`, `service3`) receive the event.
4. `service2` writes event to PostgreSQL.
5. `service3` logs event.
6. `GET /messages` on `service2` reads stored events from Postgres.

## Important behavior to know

- Redis Pub/Sub is non-durable:
  - If a consumer is down or not subscribed, it misses messages.
  - That is why `subscriber_count` can be `1` or `2` depending on active subscribers.
- Postgres storage in this setup is temporary because of `emptyDir`.
  - For persistence across pod restarts, use `PersistentVolumeClaim` instead.
