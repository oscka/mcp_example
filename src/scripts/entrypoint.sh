#!/bin/bash
set -e

echo "컨테이너 초기화 및 환경 점검 시작..."

# 1. SSH 키 권한 고정
if [ -f "/app/secrets/.ssh/agent_key" ]; then
    echo "SSH Private Key 권한 설정"
    chmod 600 /app/secrets/.ssh/agent_key
fi

if [ ! -f "/app/data/infra_state.db" ]; then
    echo "DB 파일 생성"
    touch /app/data/infra_state.db
fi

echo "Ansible community.proxmox collection 설치 중..."
ansible-galaxy collection install community.proxmox --force

echo "Terraform Plugin Provider 캐시 중..."
export TF_PLUGIN_CACHE_DIR="/tmp/terraform-cache"
mkdir -p $TF_PLUGIN_CACHE_DIR

for provider_dir in terraform/*/; do
    if [ -d "$provider_dir" ]; then
        provider_name=$(basename "$provider_dir")
        echo ">> Initializing [$provider_name] provider..."

        (
            cd "$provider_dir"
            rm -rf .terraform
            terraform init -backend=false -input=false
        )
    fi
done

echo "환경변수 설정 중..."
export PYTHONPATH=$PYTHONPATH:/app

echo "환경 설정 완료. MCP Server 시작."
echo "------------------------------------------------"

exec python mcp_server/main.py
