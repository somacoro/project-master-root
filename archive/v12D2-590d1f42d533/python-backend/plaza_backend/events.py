"""JSONLイベントログ。全イベントに run_id, session_id, event_id, request_id, timestamp, scene_revision。"""
import json
import uuid
from datetime import datetime, timezone


class EventLogger:
    def __init__(self, path, run_id, session_id):
        self.path = path
        self.run_id = run_id
        self.session_id = session_id

    def emit(self, event_type, request_id, scene_revision, **payload):
        event = {
            "event_type": event_type,
            "run_id": self.run_id,
            "session_id": self.session_id,
            "event_id": uuid.uuid4().hex,
            "request_id": request_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "scene_revision": scene_revision,
            **payload,
        }
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
        return event
