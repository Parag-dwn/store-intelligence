from typing import Optional, Literal
from pydantic import BaseModel, Field
import uuid
from datetime import datetime

EventType = Literal[
    "ENTRY", 
    "EXIT", 
    "ZONE_ENTER", 
    "ZONE_EXIT", 
    "ZONE_DWELL", 
    "BILLING_QUEUE_JOIN", 
    "BILLING_QUEUE_ABANDON", 
    "REENTRY"
]

class EventMetadata(BaseModel):
    queue_depth: Optional[int] = None
    sku_zone: Optional[str] = None
    session_seq: Optional[int] = None

class BehavioralEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    store_id: str
    camera_id: str
    visitor_id: str
    event_type: EventType
    timestamp: str
    zone_id: Optional[str] = None
    dwell_ms: Optional[int] = 0
    is_staff: bool = False
    confidence: float
    metadata: EventMetadata = Field(default_factory=EventMetadata)

