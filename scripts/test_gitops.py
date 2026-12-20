"""Offline release and admission-contract regression tests."""
import pathlib
import subprocess
import unittest

import yaml

import release
import verify_render


class GitOps(unittest.TestCase):
    def test_project_boundaries(self):
        projects = yaml.safe_load(pathlib.Path("infra/terraform/argo.yaml").read_text())["extraObjects"]
        specs = {p["metadata"]["name"]: p["spec"] for p in projects}
        for env in ["dev", "prod", "bootstrap", "default"]:
            self.assertEqual(specs[env]["clusterResourceWhitelist"], [])
        for path in pathlib.Path("gitops").rglob("*.yaml"):
            for obj in yaml.safe_load_all(path.read_text()):
                if obj["kind"] != "Application":
                    continue
                spec = obj["spec"]
                project = specs[spec["project"]]
                self.assertNotEqual(spec["project"], "default")
                self.assertIn(spec["destination"], project["destinations"])
                self.assertIn(spec["source"]["repoURL"], project["sourceRepos"])

    def test_release_contract(self):
        revision = "b" * 40
        digest = "sha256:" + "a" * 64
        for rev, ref in [("main", digest), (revision, "latest"), (revision, "")]:
            with self.assertRaises(ValueError):
                release.application("prod", rev, ref)
        prod = release.application("prod", revision, digest)["spec"]
        self.assertNotIn("automated", prod["syncPolicy"])
        self.assertEqual(prod["source"]["targetRevision"], revision)
        args = ["helm", "template", "shop-prod", "charts/shop-app", "-f",
                "charts/shop-app/values-prod.yaml", "--set", "image.private=true",
                "--set-string", "image.repository=" + release.IMAGE]
        self.assertNotEqual(subprocess.run(args, capture_output=True).returncode, 0)
        docs = list(yaml.safe_load_all(subprocess.check_output(args + ["--set-string", "image.digest=" + digest])))
        jobs = [doc for doc in docs if doc["kind"] == "Job"]
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["metadata"]["annotations"]["argocd.argoproj.io/hook"], "PreSync")
        for doc in docs:
            if doc["kind"] in ("Deployment", "Job"):
                pod = doc["spec"]["template"]["spec"]
                self.assertNotIn("initContainers", pod)
                self.assertEqual(pod["imagePullSecrets"], [{"name": "ghcr-read"}])
                self.assertEqual(pod["containers"][0]["image"], release.IMAGE + "@" + digest)

    def test_signature_required(self):
        policy = yaml.safe_load(pathlib.Path("gitops/resources/controls/signatures.yaml").read_text())
        check = policy["spec"]["rules"][1]["verifyImages"][0]
        self.assertTrue(check["required"] and check["verifyDigest"])
        self.assertEqual(check["failureAction"], "Enforce")
        keyless = check["attestors"][0]["entries"][0]["keyless"]
        self.assertEqual(keyless["issuer"], "https://token.actions.githubusercontent.com")
        self.assertEqual(keyless["subject"], "https://github.com/XXOlegXXr/devops_platform/"
                         ".github/workflows/delivery.yaml@refs/heads/main")

    def test_unpinned_pod_and_cronjob(self):
        pod = {"containers": [{"name": "bad", "image": "busybox:latest"}]}
        cron = {"jobTemplate": {"spec": {"template": {"spec": pod}}}}
        for kind, spec in [("Pod", pod), ("CronJob", cron)]:
            verify_render.issues.clear()
            verify_render.inspect("test", yaml.safe_dump({
                "kind": kind, "apiVersion": "v1", "metadata": {"name": "bad"}, "spec": spec}))
            self.assertEqual(len(verify_render.issues), 3)


if __name__ == "__main__":
    unittest.main()
