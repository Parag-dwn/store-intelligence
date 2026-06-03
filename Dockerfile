# Optimized single-stage Dockerfile for containerizing the Store Intelligence FastAPI application.
# Uses Astral uv to install dependencies directly into the system Python, avoiding heavy venv layer copying.

FROM python:3.12-slim

WORKDIR /app

# Install system dependencies needed for OpenCV / GUI libraries
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Install Astral uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Copy only the requirements file
COPY requirements.txt .

# Install dependencies using uv directly into system python (fast, lightweight, no venv overhead)
# Pre-install CPU-only PyTorch and Torchvision to save gigabytes of space and prevent WSL resource exhaust crashes
RUN uv pip install --system --no-cache --index-url https://download.pytorch.org/whl/cpu torch torchvision
RUN uv pip install --system --no-cache -r requirements.txt

ENV PYTHONUNBUFFERED=1

# Copy application source code
COPY app/ ./app/
COPY data/ ./data/
COPY pipeline/ ./pipeline/
COPY dashboard/ ./dashboard/

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
