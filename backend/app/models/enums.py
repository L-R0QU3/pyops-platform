import enum


class RoleName(str, enum.Enum):
    ADMIN = "admin"
    TECHNICIAN = "technician"
    VIEWER = "viewer"


class CheckType(str, enum.Enum):
    HTTP = "http"
    HTTPS = "https"
    TCP = "tcp"
    PING = "ping"


class MonitorStatus(str, enum.Enum):
    ONLINE = "ONLINE"
    OFFLINE = "OFFLINE"
    WARNING = "WARNING"
    UNKNOWN = "UNKNOWN"


class Severity(str, enum.Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class EventType(str, enum.Enum):
    WENT_OFFLINE = "WENT_OFFLINE"
    WENT_ONLINE = "WENT_ONLINE"
    WARNING_DETECTED = "WARNING_DETECTED"
    EXECUTION_ERROR = "EXECUTION_ERROR"


class AssetStatus(str, enum.Enum):
    ACTIVE = "active"
    IN_REPAIR = "in_repair"
    RETIRED = "retired"
