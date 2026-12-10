#!/bin/sh
set -eu

if [ "${1:-}" = "serve" ]; then
    exec uvicorn ml.sagemaker.serve:app --host 0.0.0.0 --port 8080
fi

exec "$@"
