from pydantic import BaseModel


class DashboardConfig(BaseModel):
    dashboard_host: str
    dashboard_port: int
    websocket_addresses: list[str]
