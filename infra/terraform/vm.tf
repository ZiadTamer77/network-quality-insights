# The ready-made Ubuntu disk image. Proxmox downloads it itself.
resource "proxmox_download_file" "ubuntu" {
  node_name    = var.proxmox_node
  datastore_id = "local"
  content_type = "import"
  url          = "https://cloud-images.ubuntu.com/resolute/current/resolute-server-cloudimg-amd64.img"
  file_name    = "ubuntu-26.04-server.qcow2"

  # Ubuntu updates this file often. Do not download it again on every apply.
  overwrite = false
}

resource "proxmox_virtual_environment_vm" "nqi" {
  name        = "nqi"
  description = "Kubernetes server for Network Quality Insights. Managed by Terraform."
  tags        = ["nqi", "terraform"]
  node_name   = var.proxmox_node
  on_boot     = true # start again when the Proxmox host starts

  # The guest agent is not in the Ubuntu image, so Terraform must not wait for it.
  agent {
    enabled = false
  }
  stop_on_destroy = true

  cpu {
    cores = 4
    type  = "host"
  }

  memory {
    dedicated = 12288
  }

  disk {
    datastore_id = var.vm_disk_storage
    import_from  = proxmox_download_file.ubuntu.id
    interface    = "scsi0"
    size         = 60
    discard      = "on" # give freed space back to Proxmox
  }

  network_device {
    bridge = "vmbr0"
  }

  operating_system {
    type = "l26"
  }

  # Ubuntu cloud images expect a serial console.
  serial_device {}

  # cloud-init: what the server sets up on its first boot.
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
