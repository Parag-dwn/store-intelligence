import uuid
import time
from datetime import datetime

class SessionTracker:
    def __init__(self):
        # Maps ByteTrack track_id -> unique visitor_id
        self.active_tracks = {}
        
        # State tracking per visitor_id
        # {visitor_id: {"current_zone": "SKINCARE", "zone_enter_time": 1234567, "dwell_emitted": False, "is_staff": False}}
        self.visitor_state = {}
        
        # Maps track_id -> last seen timestamp in milliseconds
        self.track_last_seen_ms = {}
        
        # For Re-ID: {visitor_id: {"last_seen": timestamp, "feature": color_hist, "last_pos": bbox}}
        self.exited_visitors = {}

    def get_or_create_visitor(self, track_id, bbox, frame, staff_filter=None, timestamp_ms=0):
        # Update last seen timestamp in milliseconds
        self.track_last_seen_ms[track_id] = timestamp_ms
        
        if track_id not in self.active_tracks:
            # Re-ID logic would go here. For now, generate new visitor_id.
            visitor_id = f"VIS_{uuid.uuid4().hex[:8]}"
            self.active_tracks[track_id] = visitor_id
            
            is_staff = False
            if staff_filter:
                is_staff = staff_filter.is_staff(frame, bbox)
                
            self.visitor_state[visitor_id] = {
                "current_zone": None,
                "zone_enter_time": None,
                "dwell_emitted": False,
                "is_staff": is_staff,
                "queue_depth": 0
            }
            return visitor_id, True, self.visitor_state[visitor_id]["is_staff"] # is_new=True
            
        visitor_id = self.active_tracks[track_id]
        return visitor_id, False, self.visitor_state[visitor_id]["is_staff"]

    def update_zone(self, visitor_id, new_zone, timestamp_ms, emitter, base_event_data):
        state = self.visitor_state.get(visitor_id)
        if not state:
            return []
            
        current_zone = state["current_zone"]
        events_emitted = []
        
        if new_zone != current_zone:
            if current_zone is not None:
                # Emit ZONE_EXIT for old zone
                evt = base_event_data.copy()
                evt.update({
                    "event_type": "ZONE_EXIT",
                    "zone_id": current_zone,
                    "dwell_ms": timestamp_ms - state["zone_enter_time"]
                })
                emitter.emit(evt)
                events_emitted.append("ZONE_EXIT")
                
                if current_zone == "BILLING_QUEUE":
                    evt_abandon = base_event_data.copy()
                    evt_abandon.update({"event_type": "BILLING_QUEUE_ABANDON", "zone_id": current_zone})
                    emitter.emit(evt_abandon)
                    events_emitted.append("BILLING_QUEUE_ABANDON")
                
            if new_zone is not None:
                # Emit ZONE_ENTER for new zone
                evt = base_event_data.copy()
                evt.update({
                    "event_type": "ZONE_ENTER",
                    "zone_id": new_zone,
                    "dwell_ms": 0
                })
                emitter.emit(evt)
                events_emitted.append("ZONE_ENTER")
                
                if new_zone == "BILLING_QUEUE":
                    state["queue_depth"] += 1
                    evt_join = base_event_data.copy()
                    evt_join.update({
                        "event_type": "BILLING_QUEUE_JOIN", 
                        "zone_id": new_zone,
                        "metadata": {"queue_depth": state["queue_depth"]}
                    })
                    emitter.emit(evt_join)
                    events_emitted.append("BILLING_QUEUE_JOIN")
                
            state["current_zone"] = new_zone
            state["zone_enter_time"] = timestamp_ms
            state["dwell_emitted"] = False
            
        else:
            # Check for ZONE_DWELL
            if current_zone is not None and not state["dwell_emitted"]:
                dwell_time = timestamp_ms - state["zone_enter_time"]
                if dwell_time >= 30000: # 30 seconds
                    evt = base_event_data.copy()
                    evt.update({
                        "event_type": "ZONE_DWELL",
                        "zone_id": current_zone,
                        "dwell_ms": dwell_time
                    })
                    emitter.emit(evt)
                    state["dwell_emitted"] = True
                    events_emitted.append("ZONE_DWELL")
                    
        return events_emitted

    def check_expired_tracks(self, current_time_ms, grace_period_ms):
        """
        Identifies and removes active tracks that have not been seen in the last grace_period_ms.
        Returns a list of tuples: (visitor_id, is_staff) for all officially expired tracks.
        """
        expired = []
        for track_id, last_seen in list(self.track_last_seen_ms.items()):
            if track_id in self.active_tracks:
                if current_time_ms - last_seen > grace_period_ms:
                    visitor_id, is_staff = self.remove_track(track_id)
                    if visitor_id:
                        expired.append((visitor_id, is_staff))
        return expired

    def remove_track(self, track_id):
        if track_id in self.active_tracks:
            visitor_id = self.active_tracks.pop(track_id)
            is_staff = False
            if visitor_id in self.visitor_state:
                is_staff = self.visitor_state[visitor_id].get("is_staff", False)
                # Store features for Re-ID
                self.exited_visitors[visitor_id] = {
                    "last_seen": time.time()
                }
                del self.visitor_state[visitor_id]
            if track_id in self.track_last_seen_ms:
                del self.track_last_seen_ms[track_id]
            return visitor_id, is_staff
        return None, False

