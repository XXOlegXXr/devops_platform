"""Check pod specs and the CRD schemas supplied by the pinned Helm charts."""
import pathlib
import re

import jsonschema
import yaml

loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
loader.add_constructor("tag:yaml.org,2002:value", loader.construct_scalar)
schemas = {}
objects = []
issues = []


def inspect(origin, stream):
    for obj in yaml.load_all(stream, Loader=loader):
        if not obj:
            continue
        kind = obj["kind"]
        ident = f"{origin}/{kind}/{obj['metadata'].get('name')}"
        if kind == "CustomResourceDefinition":
            spec = obj["spec"]
            for version in spec["versions"]:
                if version["served"] and "schema" in version:
                    schemas[(spec["group"] + "/" + version["name"], spec["names"]["kind"])] = (
                        version["schema"]["openAPIV3Schema"]
                    )
            continue
        objects.append((ident, obj))
        if kind == "ClusterRoleBinding" and obj["roleRef"]["name"] == "cluster-admin":
            issues.append(f"{ident} binds cluster-admin")
        if kind == "Pod":
            pod = obj["spec"]
        elif kind == "CronJob":
            pod = obj["spec"]["jobTemplate"]["spec"]["template"]["spec"]
        elif kind in {"Deployment", "StatefulSet", "DaemonSet", "Job", "ReplicaSet"}:
            pod = obj["spec"]["template"]["spec"]
        else:
            continue
        for container in (pod.get("initContainers") or []) + pod["containers"]:
            label = f"{ident}/{container['name']}"
            ref = container["image"]
            if not re.search(r"(:[^/:@]+|@sha256:[a-f0-9]{64})$", ref) or ":latest" in ref:
                issues.append(f"{label} floating image {ref}")
            for field in ("requests", "limits"):
                limits = (container.get("resources") or {}).get(field, {})
                if not all(limits.get(key) for key in ("cpu", "memory")):
                    issues.append(f"{label} incomplete {field}")


def validate():
    checked = 0
    for ident, obj in objects:
        api = obj["apiVersion"]
        schema = schemas.get((api, obj["kind"]))
        if schema is None:
            if ident.startswith("gitops/") and api.split("/")[0] not in {
                "v1", "apps", "batch", "networking.k8s.io", "rbac.authorization.k8s.io",
                "policy", "autoscaling", "helm.cattle.io",
            }:
                issues.append(f"{ident} missing schema for {api}")
            continue
        validator = jsonschema.Draft4Validator(schema)
        for error in validator.iter_errors(obj):
            issues.append(f"{ident} {list(error.path)} {error.message[:150]}")
        checked += 1
    print(f"Checked {checked} custom resources against chart CRDs")
    return issues


def inspect_repo():
    for path in pathlib.Path("gitops").rglob("*.yaml"):
        if path.is_file():
            inspect(str(path), path.read_bytes())
