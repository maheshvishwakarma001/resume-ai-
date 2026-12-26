from datetime import date, datetime
import uuid
from pydantic import BaseModel


class TenancyResponse(BaseModel):
    id: uuid.UUID
    property_id: uuid.UUID
    landlord_id: uuid.UUID
    tenant_id: uuid.UUID
    start_date: date
    end_date: date
    monthly_rent_paise: int
    security_deposit_paise: int
    currency: str
    status: str
    created_at: datetime
