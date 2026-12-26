locals {
  app_host = "nqi.${var.domain}"

  # public name => address inside the cluster
  tools = {
    "nqi-argocd"  = "http://argocd-server.argocd.svc.cluster.local:80"
    "nqi-grafana" = "http://monitoring-grafana.monitoring.svc.cluster.local:80"
    "nqi-mlflow"  = "http://mlflow.nqi.svc.cluster.local:5000"
    "nqi-jaeger"  = "http://jaeger.monitoring.svc.cluster.local:16686"
    "nqi-api"     = "http://api.nqi.svc.cluster.local:80"
  }
}

# 1. Who may log in
resource "cloudflare_zero_trust_access_policy" "admins" {
  account_id       = var.cloudflare_account_id
  name             = "nqi admins"
  decision         = "allow"
  session_duration = "8h"
  include          = [for address in var.admin_emails : { email = { email = address } }]
}

# 2. The login page, one per tool
resource "cloudflare_zero_trust_access_application" "tools" {
  for_each = local.tools

  account_id       = var.cloudflare_account_id
  name             = each.key
  type             = "self_hosted"
  domain           = "${each.key}.${var.domain}"
  session_duration = "8h"

  policies = [{
    id         = cloudflare_zero_trust_access_policy.admins.id
    precedence = 1
  }]
}

# 3. The tunnel
resource "cloudflare_zero_trust_tunnel_cloudflared" "nqi" {
  account_id = var.cloudflare_account_id
  name       = "nqi"
  config_src = "cloudflare" # its rules live in Cloudflare, not in a local file
}

# 4. Which address goes where
resource "cloudflare_zero_trust_tunnel_cloudflared_config" "nqi" {
  account_id = var.cloudflare_account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.nqi.id

  config = {
    ingress = concat(
      [{ hostname = local.app_host, service = "http://nginx.nqi.svc.cluster.local:80" }],
      [for name, service in local.tools : { hostname = "${name}.${var.domain}", service = service }],
      [{ service = "http_status:404" }], # anything else: "not found"
    )
  }

  depends_on = [cloudflare_zero_trust_access_application.tools] # login first, address second
}

# 5. DNS for the public page
resource "cloudflare_dns_record" "app" {
  zone_id = var.cloudflare_zone_id
  name    = local.app_host
  type    = "CNAME"
  content = "${cloudflare_zero_trust_tunnel_cloudflared.nqi.id}.cfargotunnel.com"
  proxied = true
  ttl     = 1
}

# 5b. DNS for the tools
resource "cloudflare_dns_record" "tools" {
  for_each = local.tools

  zone_id = var.cloudflare_zone_id
  name    = "${each.key}.${var.domain}"
  type    = "CNAME"
  content = "${cloudflare_zero_trust_tunnel_cloudflared.nqi.id}.cfargotunnel.com"
  proxied = true
  ttl     = 1

  depends_on = [cloudflare_zero_trust_access_application.tools]
}
