import os
from pathlib import Path

def create_structure():
    base_dir = Path(r"d:\store-intelligence")
    
    # Define directories
    directories = [
        "pipeline",
        "app",
        "tests",
        "docs"
    ]
    
    # Define files with initial comments or empty content
    files = {
        "pipeline/detect.py": "# Main detection + tracking script\n",
        "pipeline/tracker.py": "# Re-ID / tracking logic\n",
        "pipeline/emit.py": "# Event schema + emission\n",
        "pipeline/run.sh": "#!/bin/bash\n# One command to process all clips -> events\n",
        "app/main.py": "# FastAPI entrypoint\n",
        "app/models.py": "# Pydantic event schema\n",
        "app/ingestion.py": "# Ingest, dedup\n",
        "app/metrics.py": "# Real-time metric computation\n",
        "app/funnel.py": "# Funnel + session logic\n",
        "app/anomalies.py": "# Anomaly detection\n",
        "app/health.py": "# Health check endpoint\n",
        "tests/test_pipeline.py": "# Include prompt block header\n",
        "tests/test_metrics.py": "",
        "tests/test_anomalies.py": "",
        "docs/DESIGN.md": "# Architecture + AI-assisted decisions\n",
        "docs/CHOICES.md": "# 3 decisions with full reasoning\n",
        "docker-compose.yml": "# Docker compose configuration\n",
        "README.md": "# Store Intelligence Pipeline\n"
    }
    
    # Create directories
    for d in directories:
        dir_path = base_dir / d
        dir_path.mkdir(parents=True, exist_ok=True)
        print(f"Created directory: {dir_path}")
        
    # Create files
    for f, content in files.items():
        file_path = base_dir / f
        if not file_path.exists():
            with open(file_path, "w") as fp:
                fp.write(content)
            print(f"Created file: {file_path}")
        else:
            print(f"File already exists: {file_path}")

if __name__ == "__main__":
    create_structure()
