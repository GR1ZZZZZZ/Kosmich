FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libc-dev \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy project files
COPY . .

# Create data directory for databases
RUN mkdir -p /app/bots/data

# Environment variables will be provided by Amvera
# Required: TELEGRAM_BOT_TOKEN_TASKS, ADMIN_ID, HELP_PHOTO_FID, etc.
# See .env.example for full list

# Run the tasks bot
CMD ["python", "-m", "bots.tasks"]