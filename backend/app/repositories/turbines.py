import uuid

from sqlalchemy import Connection, select

from app.models import Turbine
from app.schemas.telemetry import TurbineInfo


def load_turbine_infos(connection: Connection) -> dict[uuid.UUID, TurbineInfo]:
    rows = connection.execute(select(Turbine.id, Turbine.rated_power_kw)).all()
    return {row.id: TurbineInfo(rated_power_kw=row.rated_power_kw) for row in rows}
