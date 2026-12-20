"""Generate one immutable application per environment. No cluster credentials."""
import argparse
import pathlib
import re

import yaml

REPO = "git@github.com:XXOlegXXr/devops_platform.git"
IMAGE = "ghcr.io/xxolegxxr/shop-app"
BOOTSTRAP = "c0e171a1f20b731c97df30726452681c32b4bc52"


def path(env):
    return pathlib.Path(f"gitops/core/shop-{env}.yaml")


def application(env, revision, digest):
    if env not in {"dev", "prod"} or not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("expected a release environment and a commit SHA")
    if digest:
        if not re.fullmatch("sha256:[0-9a-f]{64}", digest):
            raise ValueError("expected a sha256 image digest")
    elif revision != BOOTSTRAP:
        raise ValueError("missing release digest")
    values = {"enabled": bool(digest), "image": {"private": True, "repository": IMAGE, "digest": digest}}
    source = {"repoURL": REPO, "targetRevision": revision, "path": "charts/shop-app",
              "helm": {"valueFiles": [f"values-{env}.yaml"], "valuesObject": values}}
    policy = {"syncOptions": ["ServerSideApply=true", "RespectIgnoreDifferences=true"]}
    if env == "dev":
        policy["automated"] = {"selfHeal": True, "prune": False}
    return {
        "apiVersion": "argoproj.io/v1alpha1", "kind": "Application",
        "metadata": {"name": f"shop-{env}", "namespace": "argocd", "labels": {"profile": "core"}},
        "spec": {"project": env, "source": source, "syncPolicy": policy,
                 "destination": {"namespace": env, "server": "https://kubernetes.default.svc"},
                 "ignoreDifferences": [{"group": "apps", "kind": "Deployment", "jsonPointers": [
                     "/spec/replicas", "/spec/template/metadata/annotations/lab.local~1secret-version"]}]},
    }


def read(env):
    current = yaml.safe_load(path(env).read_text())
    source = current["spec"]["source"]
    pair = source["targetRevision"], source["helm"]["valuesObject"]["image"]["digest"]
    if current != application(env, *pair):
        raise ValueError(f"unexpected release settings for {env}")
    return pair


def write(env, pair):
    path(env).write_text(yaml.safe_dump(application(env, *pair), sort_keys=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["dev", "prod", "check", "check-prod"])
    parser.add_argument("--commit")
    parser.add_argument("--digest")
    args = parser.parse_args()
    if args.action == "dev":
        write("dev", (args.commit, args.digest))
    elif args.action == "prod":
        pair = read("dev")
        if not pair[1]:
            raise SystemExit("promote dev first")
        write("prod", pair)
    else:
        dev, prod = read("dev"), read("prod")
        if args.action == "check-prod" and (not prod[1] or prod != dev):
            raise SystemExit("prod must match the reviewed dev release")
