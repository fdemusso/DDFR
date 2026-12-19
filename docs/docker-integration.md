# Usare DDFR come immagine Docker

L'immagine è pubblicata su GitHub Container Registry a ogni push su `main`:
`ghcr.io/fdemusso/ddfr:latest` (anche `:<versione>` per i tag `vX.Y.Z` e `:sha-<commit>`).

Esempio di `docker-compose.yml` da copiare in un altro progetto, senza clonare DDFR:

```yaml
services:
  mongodb:
    image: mongo:8
    volumes: [mongodb_data:/data/db]
    healthcheck:
      test: ["CMD", "mongosh", "--quiet", "--eval", "db.adminCommand('ping')"]
      interval: 10s
      retries: 5

  ddfr:
    image: ghcr.io/fdemusso/ddfr:latest
    ports: ["8000:8000"]
    environment:
      DB_URL: mongodb://mongodb:27017/
      DB_NAME: ddfr_db
      DB_COLLECTION: people
      APP_TOLLERANCE: "0.45"
    volumes:
      - insightface_models:/home/ddfr/.insightface
    depends_on:
      mongodb: { condition: service_healthy }

volumes:
  mongodb_data:
  insightface_models:
```

Al primo avvio il modello `buffalo_l` (~300 MB) viene scaricato nel volume `insightface_models`.
