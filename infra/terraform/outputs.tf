data "cloudflare_zero_trust_tunnel_cloudflared_token" "nqi" {
  account_id = var.cloudflare_account_id
  tunnel_id  = cloudflare_zero_trust_tunnel_cloudflared.nqi.id
}

output "server_ip" {
  value = split("/", var.vm_ip)[0]
}

output "app_url" {
  value = "https://${local.app_host}"
}

# Ansible puts this in the cluster as a secret. Show it with:
#   terraform output -raw tunnel_token
output "tunnel_token" {
  value     = data.cloudflare_zero_trust_tunnel_cloudflared_token.nqi.token
  sensitive = true
}
