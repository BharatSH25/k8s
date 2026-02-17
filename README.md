# Local Microservice Demo (Docker -> Kubernetes)

This project has 3 Python microservices + Redis + PostgreSQL:

- `service1`: FastAPI producer with `POST /publish`, publishes to Redis channel
- `service2`: consumer that subscribes Redis, logs message, stores it in PostgreSQL
- `service3`: consumer that subscribes Redis and logs message

Message flow:

`client -> service1 -> Redis pub/sub -> (service2 + service3)`

## Run with Docker Compose

```bash
docker compose up --build
```

## Test publish API

In a new terminal:

```bash
curl -X POST http://localhost:8001/publish \
  -H "Content-Type: application/json" \
  -d '{"message":"hello from local","source":"manual-test"}'
```

You should see logs in `service2` and `service3` containers.

Check stored data in service2:

```bash
curl http://localhost:8002/messages
```

## Endpoints

- `service1` health: `GET http://localhost:8001/health`
- `service2` health: `GET http://localhost:8002/health`
- `service3` health: `GET http://localhost:8003/health`
- `service2` saved messages: `GET http://localhost:8002/messages`

## Why this is good for Kubernetes practice

- One public API service + queue + two internal consumers
- Async decoupling through message queue (Redis)
- Stateful workload with PostgreSQL
- Easy to convert to Kubernetes `Deployment` + `Service` for each microservice

## Deploy on local Kubernetes (kind)

### 1) Create local cluster

```bash
kind create cluster --name ms-demo
```

### 2) Build local images

```bash
docker build -t local-ms/service1:dev ./service1
docker build -t local-ms/service2:dev ./service2
docker build -t local-ms/service3:dev ./service3
```

### 3) Load images into kind

```bash
kind load docker-image local-ms/service1:dev --name ms-demo
kind load docker-image local-ms/service2:dev --name ms-demo
kind load docker-image local-ms/service3:dev --name ms-demo
```

### 4) Apply manifests

```bash
kubectl apply -f k8s/00-namespace.yaml
kubectl apply -f k8s/01-config-secret.yaml
kubectl apply -f k8s/02-infra.yaml
kubectl apply -f k8s/03-apps.yaml
```

### 5) Verify pods

```bash
kubectl get pods -n demo-ms
```

Wait until all are `Running`.

### 6) Port-forward service1

```bash
kubectl port-forward -n demo-ms svc/service1 8001:8000
```

### 7) Publish and test

In another terminal:

```bash
curl -X POST http://localhost:8001/publish \
  -H "Content-Type: application/json" \
  -d '{"message":"hello from k8s","source":"k8s-test"}'
```

### 8) Check logs and DB-backed endpoint

```bash
kubectl logs -n demo-ms deploy/service2 --tail=50
kubectl logs -n demo-ms deploy/service3 --tail=50
kubectl port-forward -n demo-ms svc/service2 8002:8000
curl http://localhost:8002/messages
```
