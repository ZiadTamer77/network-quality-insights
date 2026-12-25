# 1. The Ubuntu disk image. Proxmox downloads it itself.
resource "proxmox_download_file" "ubuntu" {
  node_name      = var.proxmox_node
  datastore_id   = "local" # files go here, VM disks go to local-lvm
  content_type   = "import"
  url            = "https://cloud-images.ubuntu.com/resolute/current/resolute-server-cloudimg-amd64.img"
  file_name      = "ubuntu-26.04-server.qcow2"
  overwrite      = false # do not download it again on every apply
  upload_timeout = 1800  # seconds, because the image is large
}

# 2. The server
resource "proxmox_virtual_environment_vm" "nqi" {
  name        = "nqi"
  description = "Kubernetes server for Network Quality Insights. Managed by Terraform."
  tags        = ["nqi", "terraform"]
  node_name   = var.proxmox_node
  on_boot     = true # start with the Proxmox host

  agent {
    enabled = false # not in the Ubuntu image, so do not wait for it
  }
  stop_on_destroy = true

  cpu {
    cores = 4
    type  = "host" # give the VM the real CPU's features
  }

  memory {
    dedicated = 12288 # MB
  }

  disk {
    datastore_id = var.vm_disk_storage
    import_from  = proxmox_download_file.ubuntu.id
    interface    = "scsi0"
    size         = 60 # GB
    discard      = "on"
  }

  network_device {
    bridge = "vmbr0" # home LAN
  }

  operating_system {
    type = "l26" # Linux
  }
  serial_device {}

  # cloud-init: what the server sets up on its first boot
  initialization {
    datastore_id = var.vm_disk_storage

    ip_config {
      ipv4 {
        address = var.vm_ip
        gateway = var.gateway
      }
    }
    dns {
      servers = ["1.1.1.1", "8.8.8.8"]
    }
    user_account {
      username = "ziad"
      keys     = var.ssh_public_keys
    }
  }
}
