#!/bin/bash
# Makes the NodePort services inside Minikube reachable on the EC2 public IP.
# Creates 3 small systemd services (socat) that keep running after you log out
# and that go through the Kubernetes Service (so they survive pod deletion):
#   EC2:8081 -> frontend   (NodePort 30500)
#   EC2:9090 -> Prometheus (NodePort 30090)
#   EC2:3000 -> Grafana    (NodePort 30300)
set -e
MINIKUBE_IP=$(minikube ip)
echo "Minikube IP: $MINIKUBE_IP"
for pair in "app 8081 30500" "prometheus 9090 30090" "grafana 3000 30300"; do
  set -- $pair
  sudo tee /etc/systemd/system/forward-$1.service > /dev/null <<UNIT
[Unit]
Description=Forward EC2 port $2 to Minikube NodePort $3 ($1)
After=network-online.target docker.service

[Service]
ExecStart=/usr/bin/socat TCP-LISTEN:$2,fork,reuseaddr TCP:$MINIKUBE_IP:$3
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT
  sudo systemctl daemon-reload
  sudo systemctl enable --now forward-$1.service
  echo "forward-$1: EC2 port $2 -> $MINIKUBE_IP:$3"
done
systemctl --no-pager --type=service | grep forward-
