#!/bin/sh
set -e

# Run database migrations if configured
echo "--> Applying database migrations (alembic upgrade head)..."
alembic upgrade head || {
    echo "Warning: Alembic migration failed or database unreachable. Continuing..."
}

# Run baseline superuser / database seed
echo "--> Initializing database baseline data..."
python3 -m backend.app.initial_data || {
    echo "Warning: Database initial data script encountered an issue. Continuing..."
}

exec "$@"
