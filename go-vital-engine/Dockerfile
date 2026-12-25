FROM golang:1.22-alpine AS builder
WORKDIR /app
COPY go.mod go.sum* ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 GOOS=linux go build -o /railvigil-server ./cmd/server

FROM alpine:3.20
WORKDIR /app
RUN apk add --no-cache ca-certificates
COPY --from=builder /railvigil-server /app/railvigil-server
RUN mkdir -p /data
ENV RAILVIGIL_DB_PATH=/data/railvigil_jru.db
ENV RAILVIGIL_PORT=8080
EXPOSE 8080
CMD ["/app/railvigil-server"]