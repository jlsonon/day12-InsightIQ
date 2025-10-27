# InsightIQ Dockerfile
FROM python:3.11-slim

# System deps for pdfplumber/matplotlib/wordcloud
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libjpeg-dev \
    zlib1g-dev \
    libfreetype6-dev \
    libpng-dev \
    libffi-dev \
    ghostscript \
    gcc \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Install Python deps first for better caching
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy app
COPY . .

# Expose port
ENV PORT=5000
EXPOSE 5000

# Runtime environment
ENV FLASK_ENV=production \
    MPLBACKEND=Agg

# Default command (can be overridden by platform)
CMD ["gunicorn", "-w", "2", "-b", "0.0.0.0:5000", "app:app"]
