FROM python:3.14.4-slim

# 1. 기본 패키지 설치
RUN apt-get update && apt-get install -y \
    wget \
    unzip \
    curl \
    openssh-client \
    sshpass \
    && rm -rf /var/lib/apt/lists/*

# 2. Terraform 설치
ENV TERRAFORM_VERSION=1.14.8
RUN wget https://releases.hashicorp.com/terraform/${TERRAFORM_VERSION}/terraform_${TERRAFORM_VERSION}_linux_amd64.zip \
    && unzip terraform_${TERRAFORM_VERSION}_linux_amd64.zip -d /usr/local/bin/ \
    && rm terraform_${TERRAFORM_VERSION}_linux_amd64.zip

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ .

RUN chmod +x /app/scripts/entrypoint.sh

EXPOSE 8000

ENTRYPOINT ["./scripts/entrypoint.sh"]