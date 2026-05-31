# PROMPT: Create robust unit tests for SessionTracker and the detection pipeline focusing on track grace periods, frame skipping, and staff status propagation.
# CHANGES MADE: Implemented mock-based unit tests for pipeline/tracker.py and pipeline/detect.py to verify grace period expiration, reappearances, and is_staff attribute preservation.

# pyrefly: ignore [missing-import]
import pytest
from unittest.mock import MagicMock, patch
import numpy as np
from pipeline.tracker import SessionTracker
from pipeline.detect import process_video

class MockStaffFilter:
    def __init__(self, is_staff_member=False):
        self.is_staff_member = is_staff_member

    def is_staff(self, frame, bbox):
        return self.is_staff_member

def test_session_tracker_basic_flow():
    tracker = SessionTracker()
    bbox = [100, 100, 200, 300]
    frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
    
    # 1. New track entry
    visitor_id_1, is_new, is_staff = tracker.get_or_create_visitor(
        track_id=1, bbox=bbox, frame=frame, staff_filter=None, timestamp_ms=1000
    )
    assert is_new is True
    assert is_staff is False
    assert tracker.active_tracks[1] == visitor_id_1
    assert tracker.track_last_seen_ms[1] == 1000
    
    # 2. Existing track update
    visitor_id_2, is_new, is_staff = tracker.get_or_create_visitor(
        track_id=1, bbox=bbox, frame=frame, staff_filter=None, timestamp_ms=2000
    )
    assert is_new is False
    assert visitor_id_1 == visitor_id_2
    assert tracker.track_last_seen_ms[1] == 2000

def test_session_tracker_grace_period_expiration():
    tracker = SessionTracker()
    bbox = [100, 100, 200, 300]
    frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
    
    # Track seen at t=1000ms
    visitor_id, _, _ = tracker.get_or_create_visitor(
        track_id=1, bbox=bbox, frame=frame, staff_filter=None, timestamp_ms=1000
    )
    
    # Check expiration at t=3000ms (diff = 2000ms < 3000ms grace period) -> should not expire
    expired = tracker.check_expired_tracks(current_time_ms=3000, grace_period_ms=3000)
    assert len(expired) == 0
    assert 1 in tracker.active_tracks
    
    # Check expiration at t=4500ms (diff = 3500ms > 3000ms grace period) -> should expire
    expired = tracker.check_expired_tracks(current_time_ms=4500, grace_period_ms=3000)
    assert len(expired) == 1
    assert expired[0] == (visitor_id, False)
    assert 1 not in tracker.active_tracks
    assert 1 not in tracker.track_last_seen_ms

def test_session_tracker_reappear_before_grace_period():
    tracker = SessionTracker()
    bbox = [100, 100, 200, 300]
    frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
    
    # Track seen at t=1000ms
    visitor_id_first, _, _ = tracker.get_or_create_visitor(
        track_id=1, bbox=bbox, frame=frame, staff_filter=None, timestamp_ms=1000
    )
    
    # Check at t=2500ms -> not expired yet
    expired = tracker.check_expired_tracks(current_time_ms=2500, grace_period_ms=3000)
    assert len(expired) == 0
    
    # Track seen again at t=3500ms (within grace window of 2500ms last seen) -> should resume seamlessly
    visitor_id_second, is_new, _ = tracker.get_or_create_visitor(
        track_id=1, bbox=bbox, frame=frame, staff_filter=None, timestamp_ms=3500
    )
    assert is_new is False
    assert visitor_id_first == visitor_id_second
    assert tracker.track_last_seen_ms[1] == 3500

def test_session_tracker_staff_status():
    tracker = SessionTracker()
    bbox = [100, 100, 200, 300]
    frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
    staff_filter = MockStaffFilter(is_staff_member=True)
    
    # Track seen at t=1000ms, identified as staff
    visitor_id, _, is_staff = tracker.get_or_create_visitor(
        track_id=1, bbox=bbox, frame=frame, staff_filter=staff_filter, timestamp_ms=1000
    )
    assert is_staff is True
    assert tracker.visitor_state[visitor_id]["is_staff"] is True
    
    # Track removed -> should return is_staff=True
    vid, removed_is_staff = tracker.remove_track(1)
    assert vid == visitor_id
    assert removed_is_staff is True

@patch("pipeline.detect.cv2.VideoCapture")
@patch("pipeline.detect.YOLO")
@patch("pipeline.detect.EventEmitter")
@patch("pipeline.detect.ZoneClassifier")
def test_process_video_sampling_and_cleanup(MockZoneClassifier, MockEventEmitter, MockYOLO, MockVideoCapture):
    # Mock cv2.VideoCapture
    mock_cap = MagicMock()
    mock_cap.isOpened.side_effect = [True, True, True, True, False] # 4 frames, then exit
    # Return mock frames
    mock_cap.read.return_value = (True, np.zeros((1080, 1920, 3), dtype=np.uint8))
    mock_cap.get.return_value = 15.0 # FPS = 15
    MockVideoCapture.return_value = mock_cap
    
    # Mock YOLOv8 model and track output
    mock_model = MagicMock()
    mock_box = MagicMock()
    mock_box.id = MagicMock()
    mock_box.id.int().cpu().tolist.return_value = [42]
    mock_box.xyxy.cpu().numpy.return_value = np.array([[100, 100, 200, 300]])
    mock_box.conf.cpu().tolist.return_value = [0.95]
    
    mock_result = MagicMock()
    mock_result.boxes = mock_box
    mock_model.track.return_value = [mock_result]
    MockYOLO.return_value = mock_model
    
    # Mock EventEmitter
    mock_emitter = MagicMock()
    MockEventEmitter.return_value = mock_emitter
    
    # Mock ZoneClassifier
    mock_classifier = MagicMock()
    mock_classifier.get_zone.return_value = "ENTRY_THRESHOLD"
    MockZoneClassifier.return_value = mock_classifier
    
    # Run process_video with target_fps = 5.0 (sampling interval = 3)
    process_video("dummy_path.mp4", "STORE_BLR_002", "CAM_ENTRY_01", "dummy_output.jsonl", target_fps=5.0)
    
    # We had 4 frames. Sampling every 3 frames means frame 3 should be processed.
    # Total calls to model.track should be 1 (frame 3, 1-indexed) because:
    # frame_count = 1 -> skip (1 % 3 != 0)
    # frame_count = 2 -> skip (2 % 3 != 0)
    # frame_count = 3 -> process (3 % 3 == 0)
    # frame_count = 4 -> skip (4 % 3 != 0)
    assert mock_model.track.call_count == 1
    
    # Check that emitter was called to emit ENTRY and ZONE_ENTER for visitor, and finally EXIT on cleanup
    assert mock_emitter.emit.call_count > 0
    emitted_types = [call[0][0]["event_type"] for call in mock_emitter.emit.call_args_list]
    assert "ENTRY" in emitted_types
    assert "ZONE_ENTER" in emitted_types
    assert "EXIT" in emitted_types # Cleaned up remaining tracks at the end!
