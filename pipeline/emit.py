import json
import sys
from pathlib import Path
import httpx
from pydantic import ValidationError

# Ensure we can import from app.models
sys.path.append(str(Path(__file__).parent.parent))
from app.models import BehavioralEvent

class EventEmitter:
    def __init__(self, output_file: str = "events.jsonl", api_url: str = None):
        self.output_file = Path(output_file)
        self.output_file.parent.mkdir(parents=True, exist_ok=True)
        self.api_url = api_url
        self.session = httpx.Client() if api_url else None
        
        # Clear file if it exists
        if self.output_file.exists():
            self.output_file.unlink()

    def emit(self, event_data: dict):
        """
        Validates event against Pydantic schema and emits to file/API.
        """
        try:
            event = BehavioralEvent(**event_data)
            json_str = event.model_dump_json()
            
            # Write to JSONL
            with open(self.output_file, "a") as f:
                f.write(json_str + "\n")
                
            # Optional: Post to API
            if self.api_url:
                try:
                    self.session.post(self.api_url, json=[event.model_dump()], timeout=2.0)
                except httpx.RequestError as e:
                    print(f"Failed to post to API: {e}")
                    
            return event
        except ValidationError as e:
            print(f"Schema validation error: {e}")
            return None

    def close(self):
        if self.session:
            self.session.close()
