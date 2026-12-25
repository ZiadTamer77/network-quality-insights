terraform {
  required_version = ">= 1.9"

  required_providers {
    proxmox = {
      source  = "bpg/proxmox"
      version = "~> 0.127"
    }
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = "~> 5.30"
    }
  }
}

# Both tokens come from environment variables, never from a file in Git:
#   PROXMOX_VE_API_TOKEN and CLOUDFLARE_API_TOKEN
provider "proxmox" {
  endpoint = var.proxmox_url
  insecure = true # the lab Proxmox uses its own self-signed certificate
}

provider "cloudflare" {}
