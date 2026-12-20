#!/usr/bin/env bash
set -euo pipefail
python3 scripts/release.py check
python3 scripts/test_gitops.py
for env in dev prod; do
  helm lint charts/shop-app -f "charts/shop-app/values-$env.yaml"
done
yamllint -d '{extends: relaxed, rules: {line-length: disable, truthy: disable, indentation: disable}}' gitops infra/ansible infra/terraform/argo.yaml .github/workflows charts/shop-app/values*.yaml
python3 scripts/charts.py "$@"
