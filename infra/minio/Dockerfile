FROM golang:1.24.9-bookworm AS build
RUN CGO_ENABLED=0 go install github.com/minio/minio@RELEASE.2025-10-15T17-29-55Z
FROM alpine:3.22.2
COPY --from=build /go/bin/minio /usr/local/bin/minio
USER 10001:10001
HEALTHCHECK CMD SSL_CERT_FILE=/tls/ca.crt wget -q -O - https://127.0.0.1:9000/minio/health/live || exit 1
ENTRYPOINT ["minio"]
