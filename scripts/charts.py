"""Lint and render exactly the Helm inputs consumed by Terraform and Argo."""
import pathlib
import subprocess
import sys
import yaml

cache = pathlib.Path(".tools/cache")
cache.mkdir(parents=True, exist_ok=True)
entries = [("argocd", "argocd", "https://argoproj.github.io/argo-helm",
            "argo-cd", "10.18.2", pathlib.Path("infra/terraform/argo.yaml"))]
for path in pathlib.Path("gitops").glob("*/*.yaml"):
    app = yaml.safe_load(path.read_text())
    if app.get("kind") != "Application":
        continue
    spec = app["spec"]
    src = spec.get("source", {})
    if "chart" in src:
        name = app["metadata"]["name"]
        values = cache / (name + ".yaml")
        values.write_text(yaml.safe_dump(src["helm"]["valuesObject"]))
        entries.append((name, spec["destination"]["namespace"], src["repoURL"],
                        src["chart"], src["targetRevision"], values))

failed = []
for name, ns, repo, chart, version, values in entries:
    prefix = "strimzi-kafka-operator-helm-3-chart" if chart == "strimzi-kafka-operator" else chart
    archive = cache / f"{prefix}-{version}.tgz"
    args = ["-n", ns, "-f", str(values), "--kube-version", "1.35.0"]
    if not archive.exists() and "--fetch" in sys.argv:
        subprocess.run(["helm", "template", name, chart, "--repo", repo, "--version", version,
                        "--repository-cache", str(cache), *args], stdout=subprocess.DEVNULL)
    if not archive.exists():
        failed.append(f"missing {archive}")
        continue
    if subprocess.run(["helm", "lint", str(archive), *args], stdout=subprocess.DEVNULL).returncode:
        failed.append(f"{name} lint")
    rendered = subprocess.run(["helm", "template", name, str(archive), *args], stdout=subprocess.PIPE)
    if rendered.returncode:
        failed.append(f"{name} template")
        continue
    for doc in yaml.load_all(rendered.stdout, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader)):
        if not doc or doc["kind"] not in {"Deployment", "StatefulSet", "DaemonSet", "Job"}:
            continue
        pod = doc["spec"]["template"]["spec"]
        for container in (pod.get("initContainers") or []) + pod["containers"]:
            budget = container.get("resources") or {}
            for field in ["requests", "limits"]:
                if not {"cpu", "memory"}.issubset(budget.get(field, {})):
                    failed.append(f"{name}/{container['name']} missing {field}")
print("Helm upstream", len(entries), failed)
sys.exit(bool(failed))
