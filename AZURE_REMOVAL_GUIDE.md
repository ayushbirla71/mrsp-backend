# Azure Storage Removal Guide

## Overview
This guide documents the complete removal of Azure Blob Storage from the Demokrito application and its replacement with local file storage. All Azure dependencies, configurations, and code have been removed or commented out.

## Changes Made

### 1. Settings Configuration (`core/settings.py`)

#### Removed Azure Imports
```python
# BEFORE
from azure.storage.blob import BlobServiceClient

# AFTER
# from azure.storage.blob import BlobServiceClient  # REMOVED: Azure storage not used
```

#### Removed Azure Configuration
```python
# BEFORE
# Azure setup
AZURE_CONNECTION_STRING = config("AZURE_CONNECTION_STRING")
AZURE_CONTAINER_NAME = config("AZURE_CONTAINER_NAME")
AZURE_URL = config("AZURE_URL")

SERVICE_CLIENT = BlobServiceClient.from_connection_string(AZURE_CONNECTION_STRING)
AZURE_CONTAINER_CLIENT = SERVICE_CLIENT.get_container_client(AZURE_CONTAINER_NAME)

# AFTER
# Azure setup - REMOVED: Using local file storage instead
# AZURE_CONNECTION_STRING = config("AZURE_CONNECTION_STRING")
# AZURE_CONTAINER_NAME = config("AZURE_CONTAINER_NAME")
# AZURE_URL = config("AZURE_URL")

# SERVICE_CLIENT = BlobServiceClient.from_connection_string(AZURE_CONNECTION_STRING)
# AZURE_CONTAINER_CLIENT = SERVICE_CLIENT.get_container_client(AZURE_CONTAINER_NAME)
```

### 2. Utility Functions (`core/utils/utils.py`)

#### Updated Imports
```python
# BEFORE
from core.settings import (CRYPT_KEY, MEDIA_PATH, SECRET_KEY,
                           logger,
                           AZURE_CONTAINER_NAME,
                           AZURE_CONTAINER_CLIENT,
                           AZURE_URL)

# AFTER
from core.settings import (CRYPT_KEY, MEDIA_PATH, SECRET_KEY,
                           logger, MEDIA_URL)
                           # AZURE_CONTAINER_NAME,  # REMOVED: Azure not used
                           # AZURE_CONTAINER_CLIENT,  # REMOVED: Azure not used
                           # AZURE_URL)  # REMOVED: Azure not used
```

#### Replaced `save_media()` Function
```python
# BEFORE - Azure Storage
def save_media(file, path_req=None) -> str:
    # ... file processing ...
    with open(file_name, "rb") as data:
        AZURE_CONTAINER_CLIENT.upload_blob(file_path_name, data)
    logger.info("File Saved")
    os.remove(file_name)
    media_url = f"{AZURE_URL}/{AZURE_CONTAINER_NAME}/{file_path_name}"
    return media_url

# AFTER - Local Storage
def save_media(file, path_req=None) -> str:
    # ... file processing ...
    # REMOVED: Azure upload - now using local storage
    logger.info("File Saved to local storage")
    # Don't remove the file - keep it in local media directory
    media_url = f"{MEDIA_URL}{file_path_name}"
    return media_url
```

#### Replaced `generate_unique_azure_file_name()` Function
```python
# BEFORE - Azure Blob Check
def generate_unique_azure_file_name(file_path_name, base_file_name):
    counter = 1
    new_file_path_name = file_path_name
    while True:
        blob_client = AZURE_CONTAINER_CLIENT.get_blob_client(new_file_path_name)
        if not blob_client.exists():
            break
        # ... increment logic ...
    return new_file_path_name

# AFTER - Local File Check
def generate_unique_local_file_name(file_path_name, base_file_name):
    """
    Generate unique file name for local storage (replaces Azure version)
    """
    counter = 1
    new_file_path_name = file_path_name
    while True:
        full_path = os.path.join(os.path.abspath(os.curdir), MEDIA_PATH) + new_file_path_name
        if not os.path.exists(full_path):
            break
        # ... increment logic ...
    return new_file_path_name
```

#### Updated `get_file_data()` Function
```python
# BEFORE - Azure Storage
def get_file_data(file, path_req=None) -> tuple:
    # ... file processing ...
    file_path_name = generate_unique_azure_file_name(file_path, base_file_name)
    with open(file_name, "rb") as data:
        AZURE_CONTAINER_CLIENT.upload_blob(file_path_name, data)
    logger.info("Image Saved")
    os.remove(file_name)
    media_url = f"{AZURE_URL}/{AZURE_CONTAINER_NAME}/{file_path_name}"
    return media_url, file_type, file.name, file.size

# AFTER - Local Storage
def get_file_data(file, path_req=None) -> tuple:
    # ... file processing ...
    file_path_name = generate_unique_local_file_name(file_path + curr_date + "." + file_type, base_file_name)
    # REMOVED: Azure upload - now using local storage
    logger.info("Image Saved to local storage")
    # Don't remove the file - keep it in local media directory
    media_url = f"{MEDIA_URL}{file_path_name}"
    return media_url, file_type, file.name, file.size
```

### 3. Survey Forms (`survey_form/client/v1/utils/survey_forms.py`)

#### Updated Imports
```python
# BEFORE
from core.settings import AZURE_CONTAINER_CLIENT, AZURE_CONTAINER_NAME, AZURE_URL, MEDIA_PATH, MEDIA_URL, ML_HOST, SERVER_HOST

# AFTER
from core.settings import MEDIA_PATH, MEDIA_URL, ML_HOST, SERVER_HOST
# REMOVED: Azure imports - using local storage
# from core.settings import AZURE_CONTAINER_CLIENT, AZURE_CONTAINER_NAME, AZURE_URL
```

#### Updated XML File Storage
```python
# BEFORE - Azure Storage
final_xml_path = f"{MEDIA_PATH}final-{cur_date}.xml"
tree.write(final_xml_path, encoding="utf-8", xml_declaration=True)
with open(final_xml_path, "rb") as data:
    AZURE_CONTAINER_CLIENT.upload_blob(f"DemokritoFiles/{final_xml_path}", data)
print("File Saved")
os.remove(final_xml_path)
media_url = f"{AZURE_URL}/{AZURE_CONTAINER_NAME}/DemokritoFiles/{final_xml_path}"

# AFTER - Local Storage
# Create DemokritoFiles directory if it doesn't exist
demokrito_dir = f"{MEDIA_PATH}DemokritoFiles/"
os.makedirs(demokrito_dir, exist_ok=True)

final_xml_path = f"DemokritoFiles/final-{cur_date}.xml"
full_xml_path = f"{MEDIA_PATH}{final_xml_path}"
tree.write(full_xml_path, encoding="utf-8", xml_declaration=True)

# REMOVED: Azure upload - now using local storage
print("File Saved to local storage")
# Don't remove the file - keep it in local media directory
media_url = f"{MEDIA_URL}{final_xml_path}"
```

### 4. Dependencies (`requirements.txt`)

#### Removed Azure Packages
```python
# BEFORE
azure-core==1.30.1
azure-storage-blob==12.19.1

# AFTER
# azure-core==1.30.1  # REMOVED: Azure not used
# azure-storage-blob==12.19.1  # REMOVED: Azure not used
```

### 5. Environment Variables (`.env`)

#### Remove These Variables
```bash
# Remove these from your .env file:
AZURE_CONNECTION_STRING=DefaultEndpointsProtocol=https;AccountName=dummy;AccountKey=dummy;EndpointSuffix=core.windows.net
AZURE_CONTAINER_NAME=dummy-container
AZURE_URL=https://dummy.blob.core.windows.net/
```

## File Storage Changes

### Before (Azure Blob Storage)
- Files uploaded to Azure Blob Storage
- Files deleted from local storage after upload
- URLs pointed to Azure blob endpoints
- Required Azure connection string and credentials

### After (Local File Storage)
- Files stored in local `media/` directory
- Files remain in local storage (not deleted)
- URLs point to local media endpoints
- No external dependencies or credentials needed

## Directory Structure

### Local Media Directory Structure
```
demokrito-DEV-backend/
├── media/
│   ├── CompanyMedia/          # Company files
│   ├── attachment_files/      # Attachment files
│   ├── DemokritoFiles/        # Survey XML files
│   ├── documents/             # Document converter files
│   └── user-profile-pictures/ # User avatars
```

## Migration Steps

### 1. Update Dependencies
```bash
# Remove Azure packages (if installed)
pip uninstall azure-storage-blob azure-core

# Install updated requirements
pip install -r requirements.txt
```

### 2. Update Environment
```bash
# Remove Azure variables from .env file
# Keep only necessary variables:
OPENAI_API_KEY=your-openai-key
DB_NAME=demokrito
# ... other non-Azure variables
```

### 3. Ensure Media Directory Exists
```bash
# Create media directories if they don't exist
mkdir -p media/CompanyMedia
mkdir -p media/attachment_files
mkdir -p media/DemokritoFiles
mkdir -p media/documents
mkdir -p media/user-profile-pictures
```

### 4. Update Django Settings
```python
# Ensure these settings are configured in settings.py
MEDIA_URL = '/media/'
MEDIA_ROOT = os.path.join(BASE_DIR, 'media')

# Add to urls.py for serving media files in development
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    # ... your URL patterns
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
```

## Benefits of Local Storage

### Advantages
1. **No External Dependencies**: No need for Azure credentials or connection
2. **Simplified Deployment**: No cloud storage configuration required
3. **Cost Effective**: No Azure storage costs
4. **Faster Development**: Immediate file access without network calls
5. **Easier Debugging**: Files visible in local filesystem

### Considerations
1. **Backup**: Ensure regular backups of media directory
2. **Scaling**: For production, consider cloud storage for scalability
3. **Storage Space**: Monitor local disk space usage
4. **File Serving**: Configure web server (Nginx) to serve media files efficiently

## Production Deployment Notes

### Nginx Configuration for Media Files
```nginx
# Add to your Nginx configuration
location /media/ {
    alias /path/to/your/project/media/;
    expires 1y;
    add_header Cache-Control "public, immutable";
}
```

### File Permissions
```bash
# Set appropriate permissions for media directory
chmod -R 755 media/
chown -R www-data:www-data media/  # Adjust user/group as needed
```

## Testing

### Verify Changes
1. **File Upload**: Test file upload functionality
2. **File Access**: Verify files are accessible via URLs
3. **Document Converter**: Test document to XML conversion
4. **Survey Export**: Test survey XML file generation

### Common Issues
1. **Permission Errors**: Ensure media directory is writable
2. **URL Issues**: Verify MEDIA_URL is correctly configured
3. **Missing Directories**: Ensure all required subdirectories exist

## Rollback Plan

If you need to restore Azure functionality:
1. Uncomment Azure configurations in settings.py
2. Uncomment Azure imports and function calls
3. Reinstall Azure packages: `pip install azure-storage-blob azure-core`
4. Restore Azure environment variables
5. Update function calls to use Azure versions

---

**Note**: All Azure-related code has been commented out (not deleted) to allow for easy restoration if needed in the future.
