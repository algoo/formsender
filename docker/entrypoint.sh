#!/bin/sh
# Starts gunicorn and the RQ worker under supervisord.
# DEBUG=True selects the development config (auto-reload on code changes).
set -eu

debug_value=$(printf '%s' "${DEBUG:-False}" | tr '[:upper:]' '[:lower:]')

if [ "$debug_value" = "true" ] || [ "$debug_value" = "1" ] || [ "$debug_value" = "yes" ]; then
    echo "formsender: development mode (auto-reload enabled)"
    exec supervisord -n -c /opt/formsender/docker/supervisord-dev.conf
else
    echo "formsender: production mode"
    exec supervisord -n -c /opt/formsender/docker/supervisord.conf
fi
