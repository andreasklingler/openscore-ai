#!/bin/sh
# Runs at container start (nginx image hook in /docker-entrypoint.d/). Sets nginx's largest
# accepted request to the backend's upload limit plus room for the other multipart form
# parts, so the API's own "file is larger than ..." answer still covers files between the
# two limits. One setting, OPENSCORE_MAX_UPLOAD_BYTES, drives both.
set -eu

# Same default as the backend (app/core/config.py): 50 MB.
default_max_upload_bytes=52428800
form_overhead_bytes=1048576
limit_file=/etc/nginx/conf.d/request-size-limit.conf

max_upload_bytes="${OPENSCORE_MAX_UPLOAD_BYTES:-$default_max_upload_bytes}"
case "$max_upload_bytes" in
    # Empty, not only digits, or a leading zero (sh arithmetic would read it as octal).
    '' | *[!0-9]* | 0?*)
        echo "OPENSCORE_MAX_UPLOAD_BYTES must be a whole number of bytes, got '$max_upload_bytes'" >&2
        exit 1
        ;;
esac

max_request_bytes=$((max_upload_bytes + form_overhead_bytes))
echo "client_max_body_size $max_request_bytes;" > "$limit_file"
echo "Request size limit: $max_request_bytes bytes"
