output "sandbox_ip" {
  description = "생성된 샌드박스의 IP 주소"
  value = proxmox_vm_qemu.agent_sandbox.default_ipv4_address
}