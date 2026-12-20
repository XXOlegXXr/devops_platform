terraform {
  required_version = "= 1.12.2"
  required_providers {
    helm       = { source = "hashicorp/helm", version = "= 2.17.0" }
    kubernetes = { source = "hashicorp/kubernetes", version = "= 2.38.0" }
  }
}

variable "config_path" {
  type    = string
  default = "~/.kube/lab"
}

provider "kubernetes" {
  config_path = pathexpand(var.config_path)
}

provider "helm" {
  kubernetes {
    config_path = pathexpand(var.config_path)
  }
}

resource "kubernetes_namespace_v1" "lab" {
  for_each = toset(["argocd", "cert-manager", "dev", "prod", "data", "observability", "messaging", "security", "velero", "check"])
  metadata {
    name = each.key
  }
  lifecycle {
    prevent_destroy = true
  }
}

resource "kubernetes_limit_range_v1" "defaults" {
  for_each = kubernetes_namespace_v1.lab
  metadata {
    name      = "lab"
    namespace = each.value.metadata[0].name
  }
  spec {
    limit {
      type            = "Container"
      default         = { cpu = "500m", memory = "256Mi" }
      default_request = { cpu = "25m", memory = "32Mi" }
    }
  }
}

resource "helm_release" "argo" {
  name       = "argocd"
  namespace  = kubernetes_namespace_v1.lab["argocd"].metadata[0].name
  repository = "https://argoproj.github.io/argo-helm"
  chart      = "argo-cd"
  version    = "10.18.2"
  values     = [file("${path.module}/argo.yaml")]
  depends_on = [kubernetes_limit_range_v1.defaults]
}

# Bound concurrent workloads on the single-node VM, including rolling updates.
resource "kubernetes_resource_quota_v1" "workloads" {
  for_each = { dev = "2304Mi", prod = "3072Mi" }
  metadata {
    name      = "lab-budget"
    namespace = kubernetes_namespace_v1.lab[each.key].metadata[0].name
  }
  spec {
    hard = {
      "requests.memory" = each.value
      "limits.memory"   = each.key == "dev" ? "5Gi" : "7Gi"
      "pods"            = each.key == "dev" ? "18" : "24"
    }
  }
}
