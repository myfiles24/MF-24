# Use official lightweight Python image
FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install system dependencies (Ghostscript included)
RUN apt-get update && apt-get install -y \
    build-essential \
    ghostscript \
 && rm -rf /var/lib/apt/lists/*

# Copy requirements first (for Docker cache optimization)
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy all project files into container
COPY . .

# Set environment variables for Flask & Cloud Run
ENV PORT=8080
ENV PYTHONUNBUFFERED=True

# Expose Cloud Run port
EXPOSE 8080

# Start app with Gunicorn
CMD ["gunicorn", "-b", ":8080", "app:app"]