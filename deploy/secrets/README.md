# Server secrets

Stage and product keep passwords and signing keys in a `.env` file on the server. Point the process at it with `MTVP_ENV_FILE` (typically `/etc/mtvp/stage.env` or `/etc/mtvp/product.env`). The application reads that file at startup and does not override variables that are already set.

Do not commit the real file. `secrets.example.env` lists the names only. Non-secret settings for each environment live under `deploy/config/`.
