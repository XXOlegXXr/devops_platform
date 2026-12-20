#!/usr/bin/env bash
set -eu
mkdir -p .tools
export PATH="$PWD/.tools/tf:$PATH"
command -v terraform >/dev/null || { echo "Terraform 1.12.2 required" >&2; exit 1; }
terraform -chdir=infra/terraform fmt -check
terraform -chdir=infra/terraform validate
.venv/bin/pytest -q
for env in dev prod; do
  args=(-f charts/shop-app/values-$env.yaml)
  if [[ -f gitops/images/$env.yaml ]]; then args+=(-f gitops/images/$env.yaml); fi
  helm lint charts/shop-app "${args[@]}"
  helm template shop charts/shop-app "${args[@]}" >/dev/null
done
docker build --network host -t shop-app:check . >.tools/check-build.log 2>&1
yamllint -d '{extends: relaxed, rules: {line-length: disable, truthy: disable, indentation: disable}}' gitops infra/restore infra/ansible infra/terraform/argo.yaml .github/workflows charts/shop-app/values*.yaml
docker compose -f docker-compose.yml -f compose.wsl.yaml config -q
docker build --network host -t lab/minio:2025-10-15 infra/minio >.tools/minio-check.log 2>&1
ANSIBLE_HOME="$PWD/.tools/ansible" ansible-lint --offline infra/ansible/site.yml
python3 scripts/charts.py
