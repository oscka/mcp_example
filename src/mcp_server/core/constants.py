# mcp_server/core/constants.py
from enum import Enum

class ResourceState(str, Enum):
    """
    리소스의 LIFECYCLE 상태 정의
    """
    PENDING = "PENDING"
    PROVISIONING = "PROVISIONING"
    CONFIGURING = "CONFIGURING"
    RUNNING = "RUNNING"
    ERROR = "ERROR"
    DESTROYING = "DESTROYING"

    def __str__(self):
        return self.value
    
class CloudProvider(str, Enum):
    """
    리소스를 할당할 CloudProvider 정의
    """
    PROXMOX = "pm"
    AWS = "aws"
    AZURE = "az"
    
    def __str__(self):
        return self.value
    
class Flavor(str, Enum):
    """
    리소스 사양 정의
    """
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"
    
    def __str__(self):
        return self.value