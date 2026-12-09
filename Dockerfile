# Goldie 🌟 - container image
# Build & run with:  docker compose up --build   then open http://localhost:8501

FROM python:3.12-slim

WORKDIR /app

# 1. Install Python libraries first (cached between builds)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 2. Copy Goldie's code and synthetic demo data (secrets are excluded by .dockerignore)
COPY . .

EXPOSE 8501
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
