# Rotate secrets

| Secret | Where | Effect of rotating |
|---|---|---|
| `JWT_SECRET` | `.env.prod` | Everyone is signed out (access and refresh tokens stop verifying). Plan it for a quiet hour. |
| `POSTGRES_PASSWORD` | `.env.prod` and the database role | Change the role first (`ALTER ROLE`), then the env file, then `dc up -d api worker migrate`. |
| Storage keys | `.env.prod` and the B2 / S3 console | Create the new key, deploy it, then revoke the old one. Presigned URLs issued before expire on their own (5 minutes). |
| A user's password | Admin → Users, or `python -m app.cli` | They sign in with the new one; refresh tokens of a deactivated user are revoked. |

## JWT secret

```bash
openssl rand -base64 48        # put it in JWT_SECRET
dc up -d api worker            # api and worker restart with the new value
```

The API refuses to start in production with the dev default or a secret under 32 characters.
If a leak is suspected, rotate immediately and check Admin → Audit log for actions by the affected accounts.

(The code is built for one shared HS256 key. If a second service must verify tokens, move to EdDSA with key ids, as noted in `app/core/config.py`.)
