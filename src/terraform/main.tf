locals {
  vm_specs = {
    small = { cpu = 1, mem = 2048 }
    medium = { cpu = 2, mem = 4096 }
    large = { cpu = 4, mem = 8192 }
  }
  ssh_keys = join("\n", [
    file("/app/secrets/.ssh/admin_key.pub"),
    file("/app/secrets/.ssh/agent_key.pub")
  ])
}

resource "proxmox_vm_qemu" "agent_sandbox" {
  # VM Configuration
  vmid = var.vmid
  name = var.name
  pool = var.pool
  target_node = var.target_node
  clone_id = var.template_id
  full_clone = true

  tags = "sandbox,${lower(var.purpose)}"

  # Active QEMU agent
  agent = 1
  agent_timeout = 180
  os_type = "cloud_init"

  # Hardware Spec Configuration
  cpu {
    cores = local.vm_specs[var.flavor].cpu
    sockets = 1
    type = "host"
  }
  memory = local.vm_specs[var.flavor].mem

  # Network Configuration
  network {
    id = 0
    bridge = var.bridge_name
    firewall = false
    link_down = false
    model = "virtio"
  }

  # Disk Spec Configuration
  disks {
    ide {
        ide3 {
            cloudinit {
                storage = var.storage_pool
            }
        }
    }
    virtio {
        virtio0 {
            disk {
                size = var.disk_size
                storage = var.storage_pool
                discard = true
            }
        }
    }
  }

  # Cloud Init Configuration
  ciuser = "agent"
  cipassword = var.vm_password
  boot = "order=virtio0"
  ipconfig0 = "ip=dhcp"
  nameserver = var.nameserver
  searchdomain = var.searchdomain
  sshkeys = local.ssh_keys

  lifecycle {
    ignore_changes = [ network, disk ]
  }
}