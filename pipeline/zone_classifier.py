import json
from pathlib import Path
from shapely.geometry import Point, Polygon

class ZoneClassifier:
    def __init__(self, layout_path: str = "data/store_layout.json", camera_id: str = None):
        self.layout_path = Path(layout_path)
        self.camera_id = camera_id
        self.zones = {}
        self._load_zones()

    def _load_zones(self):
        if not self.layout_path.exists():
            print(f"Warning: Layout file {self.layout_path} not found. Zone classification will be disabled.")
            return

        with open(self.layout_path, "r") as f:
            data = json.load(f)
            
        for cam in data.get("cameras", []):
            if self.camera_id and cam.get("camera_id") != self.camera_id:
                continue
            for zone in cam.get("zones", []):
                zone_id = zone.get("zone_id")
                points = zone.get("polygon")
                if zone_id and points:
                    self.zones[zone_id] = Polygon(points)

    def get_zone(self, bbox) -> str:
        """
        Get the zone_id for the given bounding box.
        bbox format: [x1, y1, x2, y2]
        We use the bottom-center point of the bounding box (where the person's feet are).
        """
        if not self.zones:
            return None

        x1, y1, x2, y2 = bbox
        center_x = (x1 + x2) / 2
        bottom_y = y2
        point = Point(center_x, bottom_y)

        for zone_id, poly in self.zones.items():
            if poly.contains(point):
                return zone_id
        return None
