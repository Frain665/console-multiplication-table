# Deployment

## Docker Compose

```bash
# Запуск всех сервисов
docker compose up -d

# Просмотр логов
docker compose logs -f

# Остановка
docker compose down
```

## Production

### Environment Variables

```bash
POSTGRES_HOST=production-db.example.com
POSTGRES_PASSWORD=secure-password
REDIS_PASSWORD=secure-redis-password
LOG_LEVEL=INFO
```

### Scaling Workers

```bash
docker compose up -d --scale worker=5
```

## Monitoring

- **Prometheus**: `/metrics` endpoint
- **Grafana**: pre-configured dashboards
- **Flower**: `http://localhost:5555`

## Kubernetes

```bash
helm install scraper ./helm/
```
