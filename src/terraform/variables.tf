####################
# Provider Variables
####################
variable "pm_api_url" {
    type = string
    description = "Proxmox API 주소 (ex. https://<hostname>:<port>/api2/json)"
}

variable "pm_api_token_id" {
    type = string
    description = "Proxmox API Token ID"
}

variable "pm_api_token_secret" {
    type = string
    description = "Proxmox API Token Secret"
    sensitive = true
}

#####################
# VM Config Variables
#####################
variable "name" {
    type = string
    description = "Proxmox VM 이름"
}

variable "vmid" {
  type        = number
  description = "Proxmox VM ID"
}

variable "pool" {
    type = string
    description = "Pool 이름"
}

variable "target_node" {
    type = string
    description = "VM이 생성될 Proxmox 노드명"
}

variable "template_id" {
    type = number
    description = "Proxmox Template 이름"
}

variable "flavor" {
    type = string
    description = "Proxmox VM 사양(small, medium, large)"
}

variable "purpose" {
    type = string
    description = "Proxmox  VM의 용도"
}

################
# Disk Variables
################
variable "storage_pool" {
    type = string
    description = "Proxmox 스토리지"
}

variable "disk_size" {
    type = string
    description = "Proxmox 디스크 용량"
}

###################
# Network Variables
###################
variable "bridge_name" {
    type = string
    description = "브릿지 인터페이스 이름"
}

######################
# Cloud Init Variables
######################
variable "vm_user" {
    type = string
    description = "VM cloud-init 유저명"
}

variable "vm_password" {
    type = string
    sensitive = true
    description = "VM cloud-init 유저 비밀번호"
}

variable "nameserver" {
    type = string
    description = "DNS 서버"
}

variable "searchdomain" {
    type = string
    description = "DNS 도메인"
}