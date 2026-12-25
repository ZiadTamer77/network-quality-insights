# ---------- Proxmox ----------
variable "proxmox_url" {
  description = "Address of the Proxmox API"
  type        = string
}

variable "proxmox_node" {
  description = "Name of the Proxmox node"
  type        = string
  default     = "pve"
}

variable "vm_disk_storage" {
  description = "Proxmox storage for the VM disk"
  type        = string
  default     = "local-lvm"
}

# ---------- Server ----------
variable "vm_ip" {
  description = "Fixed IP of the server with its mask, for example 192.168.100.60/24"
  type        = string
}

variable "gateway" {
  description = "Router address"
  type        = string
}

variable "ssh_public_keys" {
  description = "Public keys that may log in to the server"
  type        = list(string)
}

# ---------- Cloudflare ----------
variable "cloudflare_account_id" {
  type = string
}

variable "cloudflare_zone_id" {
  type = string
}

variable "domain" {
  type    = string
  default = "ziadco.com"
}

variable "admin_emails" {
  description = "Only these people can open the internal tools"
  type        = list(string)
}
