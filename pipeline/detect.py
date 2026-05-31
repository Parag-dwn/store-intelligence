import cv2
import sys
from pathlib import Path
from datetime import datetime, timedelta, timezone
# pyrefly: ignore [missing-import]
from ultralytics import YOLO
# Ensure we can import pipeline modules
sys.path.append(str(Path(__file__).parent.parent))

from pipeline.emit import EventEmitter
from pipeline.zone_classifier import ZoneClassifier
from pipeline.staff_filter import StaffFilter
from pipeline.tracker import SessionTracker

def process_video(video_path: str, store_id: str, camera_id: str, output_file: str, 
                  target_fps: float = None, grace_period_ms: int = 3000):
    print(f"Processing {video_path}...")
    model = YOLO('yolov8n.pt')  # Using nano model for speed
    
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"Error opening video {video_path}")
        return

    fps = cap.get(cv2.CAP_PROP_FPS)
    if fps == 0 or fps != fps:
        fps = 15.0 # fallback
        
    emitter = EventEmitter(output_file=output_file)
    zone_classifier = ZoneClassifier(camera_id=camera_id)
    staff_filter = StaffFilter()
    tracker = SessionTracker()
    
    frame_count = 0
    start_time = datetime.now(timezone.utc)
    
    # Calculate frame sampling interval if target_fps is specified
    frame_interval = 1
    if target_fps and target_fps < fps:
        frame_interval = max(1, int(round(fps / target_fps)))
        print(f"Sampling every {frame_interval} frames to target {target_fps} FPS (Video FPS: {fps:.2f})")
    
    current_timestamp = start_time.isoformat().replace("+00:00", "Z")
    
    # Process video frame by frame
    while cap.isOpened():
        success, frame = cap.read()
        if not success:
            break
            
        frame_count += 1
        if frame_count % frame_interval != 0:
            continue
            
        current_time_ms = int((frame_count / fps) * 1000)
        # Simulated ISO timestamp for this frame
        current_timestamp = (start_time + timedelta(milliseconds=current_time_ms)).isoformat().replace("+00:00", "Z")
        
        # Run YOLOv8 tracking, persist=True is important for ByteTrack
        results = model.track(frame, persist=True, classes=[0], verbose=False) # class 0 is person
        
        current_active_tracks = set()
        
        if results[0].boxes.id is not None:
            boxes = results[0].boxes.xyxy.cpu().numpy()
            track_ids = results[0].boxes.id.int().cpu().tolist()
            confidences = results[0].boxes.conf.cpu().tolist()
            
            current_active_tracks = set(track_ids)
            
            for box, track_id, conf in zip(boxes, track_ids, confidences):
                visitor_id, is_new, is_staff = tracker.get_or_create_visitor(
                    track_id, box, frame, staff_filter, timestamp_ms=current_time_ms
                )
                
                # Base event data
                base_event = {
                    "store_id": store_id,
                    "camera_id": camera_id,
                    "visitor_id": visitor_id,
                    "timestamp": current_timestamp,
                    "is_staff": is_staff,
                    "confidence": float(conf)
                }
                
                if is_new:
                    # Check if they are at the entry threshold
                    zone = zone_classifier.get_zone(box)
                    if zone == "ENTRY_THRESHOLD" or zone is None:
                        # Assume they just entered
                        evt = base_event.copy()
                        evt.update({"event_type": "ENTRY", "zone_id": None})
                        emitter.emit(evt)
                        
                # Determine current zone
                zone = zone_classifier.get_zone(box)
                tracker.update_zone(visitor_id, zone, current_time_ms, emitter, base_event)
                
        # Check for expired tracks based on grace period
        expired = tracker.check_expired_tracks(current_time_ms, grace_period_ms)
        for visitor_id, is_staff in expired:
            exit_event = {
                "store_id": store_id,
                "camera_id": camera_id,
                "visitor_id": visitor_id,
                "timestamp": current_timestamp,
                "event_type": "EXIT",
                "is_staff": is_staff,
                "confidence": 1.0
            }
            emitter.emit(exit_event)

    # Clean up remaining active tracks at the end of the video
    remaining_tracks = list(tracker.active_tracks.keys())
    for track_id in remaining_tracks:
        visitor_id, is_staff = tracker.remove_track(track_id)
        if visitor_id:
            exit_event = {
                "store_id": store_id,
                "camera_id": camera_id,
                "visitor_id": visitor_id,
                "timestamp": current_timestamp,
                "event_type": "EXIT",
                "is_staff": is_staff,
                "confidence": 1.0
            }
            emitter.emit(exit_event)

    cap.release()
    emitter.close()
    print("Processing complete.")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", type=str, required=True, help="Path to video file")
    parser.add_argument("--store", type=str, default="STORE_BLR_002")
    parser.add_argument("--camera", type=str, default="CAM_ENTRY_01")
    parser.add_argument("--output", type=str, default="output/events.jsonl")
    parser.add_argument("--target-fps", type=float, default=None, help="Target frames per second to process")
    parser.add_argument("--grace-period-ms", type=int, default=3000, help="Grace period for lost tracks before exit")
    
    args = parser.parse_args()
    process_video(args.video, args.store, args.camera, args.output, args.target_fps, args.grace_period_ms)
