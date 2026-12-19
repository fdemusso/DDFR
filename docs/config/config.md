# Configuration

Settings are read from environment variables, or from a `.env` file in the project root
(copy [`.env.example`](https://github.com/fdemusso/DDFR/blob/main/.env.example)). With Docker, `docker-compose.yml` sets what is needed.

## Variables

### MongoDB (`DB_`)

| Variable | Default | Meaning |
| --- | --- | --- |
| `DB_URL` | `mongodb://localhost:27017/` | Connection string |
| `DB_NAME` | `ddfr_db` | Database |
| `DB_COLLECTION` | `people` | Collection (people + embeddings) |

### Logging (`LOG_`)

| Variable | Default | Meaning |
| --- | --- | --- |
| `LOG_LOGFOLDER` | `<project>/logs` | Rotating `app.log` (5 MB × 3); logs always go to stdout too |

### Service (`APP_`)

| Variable | Default | Meaning |
| --- | --- | --- |
| `APP_HOST` / `APP_PORT` | `0.0.0.0` / `8000` | Bind address (`python app/main.py`) |
| `APP_TOLLERANCE` | `0.45` | Minimum cosine similarity to accept a match; higher = stricter |
| `APP_MAX_UPLOAD_MB` | `10` | Max size of one image |
| `APP_MAX_PHOTOS` | `10` | Max photos per enrollment request |
| `APP_API_KEY` | unset | Enables API-key authentication |
| `APP_CORS_ORIGINS` | `*` | Comma separated allowed origins |
| `APP_USE_HTTPS`, `APP_KEYPATH`, `APP_CERTPATH` | `false` | TLS for `python app/main.py` (or pass `https`) |

## TLS

Easiest for a LAN: [mkcert](https://github.com/FiloSottile/mkcert)

```bash
mkcert -install
mkcert ddfr.local localhost 127.0.0.1   # writes ddfr.local+2.pem and ddfr.local+2-key.pem
```
```env
APP_USE_HTTPS=true
APP_CERTPATH=/path/ddfr.local+2.pem
APP_KEYPATH=/path/ddfr.local+2-key.pem
```
In production prefer terminating TLS in a reverse proxy.

## Code reference

::: app.config.DatabaseSettings

::: app.config.PathSettings

::: app.config.APISettings
