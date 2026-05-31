import sys
import subprocess
from pathlib import Path

def main():
    base_dir = Path(__file__).parent.parent
    cctv_dir = base_dir / "CCTV Footage"
    output_file = base_dir / "output" / "events.jsonl"
    
    if not cctv_dir.exists():
        print(f"Error: CCTV Footage directory not found at {cctv_dir}")
        sys.exit(1)
        
    cameras = {
        "CAM 1.mp4": "CAM_ENTRY_01",
        "CAM 2.mp4": "CAM_FLOOR_01",
        "CAM 3.mp4": "CAM_FLOOR_01",  # Maps to zones defined in store_layout.json
        "CAM 4.mp4": "CAM_BILLING_01",
        "CAM 5.mp4": "CAM_BILLING_01"
    }
    
    # Process at 0.5 FPS (1 frame every 2 seconds) for rapid testing.
    # Increase to 2.0 or 5.0 for production grade tracking.
    target_fps = 0.5
    
    # Process each video clip
    for video_name, camera_id in cameras.items():
        video_path = cctv_dir / video_name
        if not video_path.exists():
            print(f"Warning: Clip {video_name} not found at {video_path}, skipping...")
            continue
            
        print(f"\n==================================================")
        print(f"Processing {video_name} for camera {camera_id}...")
        print(f"==================================================")
        
        cmd = [
            sys.executable,
            str(base_dir / "pipeline" / "detect.py"),
            "--video", str(video_path),
            "--camera", camera_id,
            "--output", str(output_file),
            "--target-fps", str(target_fps)
        ]
        
        # Run process
        subprocess.run(cmd, check=True)
        
    print("\nAll video clips processed. Seeding to database...")
    subprocess.run([
        sys.executable,
        str(base_dir / "scripts" / "seed_events.py")
    ], check=True)
    
    print("\n==================================================")
    print("Pipeline execution and seeding completed successfully!")
    print("==================================================")

if __name__ == "__main__":
    main()
