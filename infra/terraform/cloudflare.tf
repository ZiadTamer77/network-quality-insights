locals {
  app_host = "nqi.${var.domain}"

  # Internal tools: public name => address inside the cluster.
  tools = {
    "nqi-argocd"  = "http://argocd-server.argocd.svc.cluster.local:80"
    "nqi-grafana" = "http://monitoring-grafana.monitoring.svc.cluster.local:80"
    "nqi-mlflow"  = "http://mlflow.nqi.svc.cluster.local:5000"
    "nqi-jaeger"  = "http://jaeger.monitoring.svc.cluster.local:16686"
  }
}

# ---------- Login for the internal tools ----------
resource "cloudflare_zero_trust_access_policy" "admins" {
  account_id       = var.cloudflare_account_id
  name             = "nqi admins"
  decision         = "allow"
  session_duration = "8h"
  include          = [for address in var.admin_emails : { email = { email = address } }]
}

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

# ---------- Tunnel ----------
resource "cloudflare_zero_trust_tunnel_cloudflared" "nqi" {
  account_id = var.cloudflare_account_id
  name       = "nqi"
  config_src = "cloudflare"
}

resource "cloudflare_zero_trust_tunnel_cloudflared_config" "nqi" {
  account_id = var.cloudflare_account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.nqi.id

  config = {
    ingress = concat(
      # The public page goes to Nginx.
      [{ hostname = local.app_host, service = "http://nginx.nqi.svc.cluster.local:80" }],
      # The tools go straight to their own service.
      [for name, service in local.tools : { hostname = "${name}.${var.domain}", service = service }],
      # Everything else gets a 404. Cloudflare requires this last rule.
      [{ service = "http_status:404" }],
    )
  }

  # Login first, address second: no tool is ever reachable without the login.
  depends_on = [cloudflare_zero_trust_access_application.tools]
}

# ---------- DNS ----------
resource "cloudflare_dns_record" "app" {
  zone_id = var.cloudflare_zone_id
  name    = local.app_host
  type    = "CNAME"
  content = "${cloudflare_zero_trust_tunnel_cloudflared.nqi.id}.cfargotunnel.com"
  proxied = true
  ttl     = 1
}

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
