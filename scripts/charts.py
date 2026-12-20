"""Lint and render exactly the Helm inputs consumed by Terraform and Argo."""
import pathlib
import subprocess
import sys
import yaml
import verify_render as checks

checks.inspect_repo()

cache = pathlib.Path(".tools/cache")
cache.mkdir(parents=True, exist_ok=True)
src_settings = {}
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
        src_settings[name] = src["helm"]
        values = cache / (name + ".yaml")
        values.write_text(yaml.safe_dump(src["helm"]["valuesObject"]))
        entries.append((name, spec["destination"]["namespace"], src["repoURL"],
                        src["chart"], src["targetRevision"], values))

failed = []
for name, ns, repo, chart, version, values in entries:
    prefix = "strimzi-kafka-operator-helm-3-chart" if chart == "strimzi-kafka-operator" else chart
    archive = cache / f"{prefix}-{version}.tgz"
    flags = ["--include-crds"]
    if name != "argocd" and src_settings.get(name, {}).get("skipTests"):
        flags.append("--skip-tests")
    args = ["-n", ns, "-f", str(values), "--kube-version", "1.35.0"]
    if not archive.exists() and "--fetch" in sys.argv:
        subprocess.run(["helm", "template", name, chart, "--repo", repo, "--version", version,
                        "--repository-cache", str(cache), *args], stdout=subprocess.DEVNULL)
    if not archive.exists():
        failed.append(f"missing {archive}")
        continue
    if subprocess.run(["helm", "lint", str(archive), *args], stdout=subprocess.DEVNULL).returncode:
        failed.append(f"{name} lint")
    command = ["helm", "template", name, str(archive), *args, *flags]
    rendered = subprocess.run(command, stdout=subprocess.PIPE)
    if rendered.returncode:
        failed.append(f"{name} template")
        continue
    checks.inspect(name, rendered.stdout)
    if name == "metrics" and rendered.stdout != subprocess.check_output(command):
        failed.append("non-deterministic metrics render")

for env in ["dev", "prod"]:
    rendered = subprocess.check_output(["helm", "template", f"shop-{env}", "charts/shop-app",
                                        "-f", f"charts/shop-app/values-{env}.yaml",
                                        "--set-string", "image.digest=sha256:" + "a" * 64])
    checks.inspect(env, rendered)
failed.extend(checks.validate())
print("Helm upstream", len(entries), failed)
sys.exit(bool(failed))
