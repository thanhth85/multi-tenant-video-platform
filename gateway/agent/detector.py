"""Event detector adapter contract; an actual model or ONVIF source supplies windows."""
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

@dataclass(frozen=True)
class Detection:
    camera_id:UUID
    starts_at:datetime
    ends_at:datetime
    kind:str

    def payload(self):
        if self.starts_at.tzinfo is None or self.ends_at<=self.starts_at:
            raise ValueError('Detection requires an ordered timezone-aware window')
        return {'camera_id':str(self.camera_id),'starts_at':self.starts_at.isoformat(),
                'ends_at':self.ends_at.isoformat(),'kind':self.kind}
