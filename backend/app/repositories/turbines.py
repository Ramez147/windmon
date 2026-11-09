import uuid

from sqlalchemy import Connection, insert, select, update
from sqlalchemy.exc import IntegrityError

from app.models import PowerCurvePoint, Turbine
from app.schemas.telemetry import TurbineInfo
from app.schemas.turbines import TurbineCreate, TurbineDetail, TurbinePosition
from app.seed.parsing import CurvePoint


class DuplicateTurbineNameError(Exception):
    """A turbine with this name already exists."""


def create_turbine(connection: Connection, turbine: TurbineCreate) -> uuid.UUID:
    """Insert turbine and power curve in the caller's transaction (SPEC §6, M9)."""
    if connection.execute(select(Turbine.id).where(Turbine.name == turbine.name)).first():
        raise DuplicateTurbineNameError(turbine.name)
    turbine_id = uuid.uuid4()
    try:
        with connection.begin_nested():
            connection.execute(
                insert(Turbine).values(id=turbine_id, **turbine.model_dump(exclude={"power_curve"}))
            )
    except IntegrityError as exc:  # concurrent insert with the same name
        raise DuplicateTurbineNameError(turbine.name) from exc
    connection.execute(
        insert(PowerCurvePoint),
        [{"turbine_id": turbine_id, **p.model_dump()} for p in turbine.power_curve],
    )
    return turbine_id


def set_position(connection: Connection, turbine_id: uuid.UUID, position: TurbinePosition) -> bool:
    """Set or clear the map position; False if the turbine does not exist."""
    result = connection.execute(
        update(Turbine)
        .where(Turbine.id == turbine_id)
        .values(latitude=position.latitude, longitude=position.longitude)
    )
    return result.rowcount == 1


def turbine_detail(connection: Connection, turbine_id: uuid.UUID) -> TurbineDetail | None:
    row = connection.execute(
        select(Turbine.__table__).where(Turbine.id == turbine_id)
    ).one_or_none()
    if row is None:
        return None
    points = connection.execute(
        select(PowerCurvePoint.wind_speed_ms, PowerCurvePoint.power_kw)
        .where(PowerCurvePoint.turbine_id == turbine_id)
        .order_by(PowerCurvePoint.wind_speed_ms)
    ).all()
    return TurbineDetail(
        id=row.id,
        name=row.name,
        location=row.location,
        cut_in_speed_ms=row.cut_in_speed_ms,
        cut_out_speed_ms=row.cut_out_speed_ms,
        rated_power_kw=row.rated_power_kw,
        latitude=row.latitude,
        longitude=row.longitude,
        power_curve=[CurvePoint(wind_speed_ms=w, power_kw=p) for w, p in points],
    )


def load_turbine_infos(connection: Connection) -> dict[uuid.UUID, TurbineInfo]:
    rows = connection.execute(select(Turbine.id, Turbine.rated_power_kw)).all()
    return {row.id: TurbineInfo(rated_power_kw=row.rated_power_kw) for row in rows}
