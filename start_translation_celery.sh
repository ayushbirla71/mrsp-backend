#!/bin/bash

# Translation Module Celery Worker Startup Script
# This script starts Celery workers specifically for translation tasks

echo "🚀 Starting Translation Module Celery Worker..."
echo "================================================"

# Check if Redis is running
echo "🔍 Checking Redis connection..."
if redis-cli ping > /dev/null 2>&1; then
    echo "✅ Redis is running"
else
    echo "❌ Redis is not running. Please start Redis first:"
    echo "   macOS: brew services start redis"
    echo "   Linux: sudo systemctl start redis-server"
    echo "   Docker: docker run -d -p 6379:6379 redis:alpine"
    exit 1
fi

# Check if virtual environment is activated
if [[ "$VIRTUAL_ENV" != "" ]]; then
    echo "✅ Virtual environment is active: $VIRTUAL_ENV"
else
    echo "⚠️  No virtual environment detected. Make sure to activate your venv first."
fi

# Check if Django project is accessible
if python manage.py check > /dev/null 2>&1; then
    echo "✅ Django project is accessible"
else
    echo "❌ Django project check failed. Make sure you're in the correct directory."
    exit 1
fi

echo ""
echo "🔄 Starting Celery worker for translation tasks..."
echo "   Worker name: translation_worker"
echo "   Queue: celery (default)"
echo "   Concurrency: 2 processes"
echo ""
echo "📝 Logs will be displayed below. Press Ctrl+C to stop."
echo "================================================"

# Start Celery worker with specific settings for translation
celery -A demokrito_mrsp worker \
    --loglevel=info \
    --concurrency=2 \
    --hostname=translation_worker@%h \
    --queues=celery \
    --prefetch-multiplier=1

echo ""
echo "🛑 Translation Celery worker stopped."
