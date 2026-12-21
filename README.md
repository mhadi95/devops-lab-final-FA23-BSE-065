# Student Notes - Microservices CI/CD on Kubernetes

DevOps Lab Final project (CSC418). A small note-taking application built from
three Python/Flask microservices and a PostgreSQL database server, delivered by
a Jenkins CI/CD pipeline to Kubernetes (Minikube) and monitored with
Prometheus and Grafana.

| Service | Port | Owns | Talks to |
|---|---|---|---|
| frontend | 5000 (NodePort 30500) | web pages | users-service, notes-service |
| users-service | 5001 | `users` table | PostgreSQL |
| notes-service | 5002 | `notes` table | PostgreSQL, users-service (checks the author exists) |
| postgres | 5432 | database server, data on a PV/PVC | - |

Pipeline stages (Jenkinsfile): Code Fetch -> Code Build (python:3.12-slim build
agent) -> Unit Tests (pytest) -> Docker Images (push to Docker Hub) ->
Functional Tests (Selenium) -> Kubernetes Deployment -> Monitoring
(kube-prometheus-stack) -> Cleanup.

Folders: `services/` (code, Dockerfiles, unit tests), `functional-tests/`
(Selenium), `k8s/` (Deployments, Services, PV, PVC, HPA), `monitoring/`
(Helm values, ServiceMonitor, Grafana dashboard), `load-testing/` (Locust),
`scripts/` (port forwards, availability check, result comparison).
