# Updated Deployment Guide (Without Azure)

## Overview
This deployment guide has been updated to remove all Azure dependencies and use local file storage instead.

## Environment Variables Changes

### Remove These Variables from .env
```bash
# REMOVE THESE - No longer needed:
AZURE_CONNECTION_STRING=DefaultEndpointsProtocol=https;AccountName=dummy;AccountKey=dummy;EndpointSuffix=core.windows.net
AZURE_CONTAINER_NAME=dummy-container
AZURE_URL=https://dummy.blob.core.windows.net/
```

### Keep These Variables in .env
```bash
# Database Configuration
DB_NAME=mrsp
DB_USERNAME=postgres
DB_PASSWORD=pg12345
DB_HOST=localhost
DB_PORT=5432

# Server Configuration
SERVER_HOST=http://localhost:8000
UI_HOST=http://localhost:3000
ML_HOST=http://localhost:8001

# Email Configuration
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_SENDER=your-email@gmail.com
EMAIL_PASSWORD=your-app-password
EMAIL_CONNECTION=True

# Security
CRYPT_KEY=your-encryption-key
SECRET_KEY=your-django-secret-key

# OpenAI Configuration
OPENAI_API_KEY=your-openai-api-key
```

## Updated Backend Deployment

### 1. Dependencies Installation
```bash
# Navigate to backend directory
cd demokrito-DEV-backend

# Activate virtual environment
source env/bin/activate  # Linux/Mac
# or
env\Scripts\activate  # Windows

# Install dependencies (Azure packages removed)
pip install -r requirements.txt
pip install gunicorn
pip install gevent
```

### 2. Media Directory Setup
```bash
# Create media directories for local file storage
mkdir -p media/CompanyMedia
mkdir -p media/attachment_files
mkdir -p media/DemokritoFiles
mkdir -p media/documents
mkdir -p media/user-profile-pictures

# Set permissions (Linux/Mac)
chmod -R 755 media/
chown -R www-data:www-data media/  # Adjust user/group as needed
```

### 3. Django Configuration
```bash
# Run migrations
python manage.py makemigrations
python manage.py migrate

# Collect static files
python manage.py collectstatic

# Test the application
python manage.py runserver 0.0.0.0:8000
```

## Updated Nginx Configuration

### Backend Nginx Configuration
```nginx
server {
    listen 80;
    server_name api-demokrito.techcorp.co;
    client_max_body_size 2024M;
    client_body_buffer_size 32k;
    client_header_buffer_size 16k;
    large_client_header_buffers 8 64k;

    location = /favicon.ico {
        access_log off;
        log_not_found off;
    }

    # Static files
    location /static/ {
        alias /root/demokrito/backend/static/;
    }

    # Media files (LOCAL STORAGE)
    location /media/ {
        alias /root/demokrito/backend/media/;
        expires 1y;
        add_header Cache-Control "public, immutable";
    }

    # API endpoints
    location / {
        include proxy_params;
        proxy_pass http://unix:/root/demokrito/backend/app.sock;
        proxy_connect_timeout 300;
        proxy_send_timeout 300;
        proxy_read_timeout 300;
    }

    access_log /var/log/nginx/demokrito_backend_access.log;
    error_log /var/log/nginx/demokrito_backend_error.log;
}
```

### Frontend Nginx Configuration (No Changes)
```nginx
server {
    listen 80;
    server_name demokrito.techcorp.co;
    client_max_body_size 2024M;

    location / {
        proxy_pass http://localhost:8001;
        proxy_read_timeout 60;
        proxy_connect_timeout 60;
        proxy_redirect off;

        # WebSocket support
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_cache_bypass $http_upgrade;
    }
}
```

## Updated Systemd Service Configuration

### Backend Service (No Changes)
```ini
[Unit]
Description=Demokrito Backend Daemon
After=network.target

[Service]
User=root
Group=www-data
WorkingDirectory=/root/demokrito/backend
ExecStart=/root/demokrito/backend/env/bin/gunicorn \
    --access-logfile /root/demokrito/backend/access.log \
    --error-logfile /root/demokrito/backend/error.log \
    --workers 2 \
    --worker-class gevent \
    --timeout 300 \
    --bind unix:/root/demokrito/backend/app.sock \
    core.wsgi:application
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

## File Storage Considerations

### Local Storage Benefits
1. **No External Dependencies**: No Azure credentials needed
2. **Simplified Setup**: No cloud storage configuration
3. **Cost Effective**: No Azure storage costs
4. **Faster Development**: Immediate file access

### Production Considerations
1. **Backup Strategy**: Regular backups of media directory
2. **Disk Space**: Monitor storage usage
3. **File Serving**: Nginx serves files efficiently
4. **Scaling**: Consider cloud storage for high-traffic production

### Backup Script Example
```bash
#!/bin/bash
# backup-media.sh
DATE=$(date +%Y%m%d_%H%M%S)
tar -czf /backup/media_backup_$DATE.tar.gz /root/demokrito/backend/media/
# Keep only last 7 days of backups
find /backup -name "media_backup_*.tar.gz" -mtime +7 -delete
```

## Testing the Deployment

### 1. File Upload Test
```bash
# Test file upload via API
curl -X POST \
  http://your-domain/document_converter/upload/ \
  -F 'file=@test_document.docx'
```

### 2. Media File Access Test
```bash
# Test media file access
curl -I http://your-domain/media/documents/test-file.pdf
# Should return 200 OK
```

### 3. Application Health Check
```bash
# Check Django application
curl http://your-domain/admin/
# Should return Django admin login page

# Check frontend
curl http://your-frontend-domain/
# Should return React application
```

## Monitoring and Maintenance

### Log Files to Monitor
```bash
# Django application logs
tail -f /root/demokrito/backend/access.log
tail -f /root/demokrito/backend/error.log

# Nginx logs
tail -f /var/log/nginx/demokrito_backend_access.log
tail -f /var/log/nginx/demokrito_backend_error.log

# System service logs
journalctl -u demokrito-backend.service -f
```

### Disk Space Monitoring
```bash
# Check disk usage
df -h

# Check media directory size
du -sh /root/demokrito/backend/media/

# Monitor largest files
find /root/demokrito/backend/media/ -type f -exec ls -lh {} \; | sort -k5 -hr | head -10
```

## SSL/HTTPS Configuration (No Changes)

The SSL configuration remains the same as in the original deployment guide:

```bash
# Get SSL certificates
sudo certbot --nginx -d demokrito.techcorp.co
sudo certbot --nginx -d api-demokrito.techcorp.co

# Test renewal
sudo certbot renew --dry-run
```

## Troubleshooting

### Common Issues After Azure Removal

1. **File Upload Errors**
   ```bash
   # Check media directory permissions
   ls -la media/
   # Should be writable by web server user
   ```

2. **Media Files Not Accessible**
   ```bash
   # Check Nginx configuration
   sudo nginx -t
   # Restart Nginx if needed
   sudo systemctl restart nginx
   ```

3. **Import Errors**
   ```bash
   # If you see Azure import errors, ensure all Azure code is commented out
   python manage.py check
   ```

### Performance Optimization

1. **Nginx Caching for Media Files**
   ```nginx
   location /media/ {
       alias /root/demokrito/backend/media/;
       expires 1y;
       add_header Cache-Control "public, immutable";
       
       # Enable gzip compression
       gzip on;
       gzip_types text/plain text/css application/json application/javascript text/xml application/xml application/xml+rss text/javascript;
   }
   ```

2. **File Cleanup Script**
   ```bash
   #!/bin/bash
   # cleanup-old-files.sh
   # Remove files older than 30 days from temp directories
   find /root/demokrito/backend/media/temp/ -type f -mtime +30 -delete
   ```

## Migration from Azure (If Needed)

If you have existing files in Azure that need to be migrated:

1. **Download from Azure** (before removing Azure code)
2. **Copy to local media directory**
3. **Update database URLs** (if file URLs are stored in database)
4. **Test file accessibility**

---

**Summary**: The deployment process is now simplified without Azure dependencies. All files are stored locally in the `media/` directory and served by Nginx. This reduces complexity and external dependencies while maintaining full functionality.
