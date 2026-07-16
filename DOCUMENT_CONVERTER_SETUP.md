# Document to XML Converter - Complete Setup Guide

## Overview
The Document to XML Converter is a new feature that allows users to upload DOCX and PDF documents and convert them to structured XML format using OpenAI's GPT-4 model. The system extracts text with formatting preservation and applies sophisticated AI processing to generate survey-compatible XML output.

## Table of Contents
1. [New Packages & Dependencies](#new-packages--dependencies)
2. [Backend Setup](#backend-setup)
3. [Frontend Setup](#frontend-setup)
4. [Configuration](#configuration)
5. [API Documentation](#api-documentation)
6. [File Structure](#file-structure)
7. [Running the Application](#running-the-application)

## New Packages & Dependencies

### Backend Dependencies
```bash
# Core document processing
pip install python-docx
pip install PyPDF2
pip install openai

# Async processing (optional - currently commented out)
pip install celery
pip install redis
```

### Frontend Dependencies
```bash
# File upload and UI components
npm install react-dropzone --legacy-peer-deps
npm install @tabler/icons-react --legacy-peer-deps
```

## Backend Setup

### 1. New Django App
A new Django app `document_converter` was created with the following structure:

```
document_converter/
├── __init__.py
├── admin.py
├── apps.py
├── models.py
├── views.py
├── urls.py
├── tasks.py (for future async processing)
├── document_processor.py (core processing logic)
└── migrations/
    └── 0001_initial.py
```

### 2. Database Models
**File:** `document_converter/models.py`

```python
class DocumentConversion(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    original_filename = models.CharField(max_length=255)
    file_type = models.CharField(max_length=10)  # 'docx' or 'pdf'
    uploaded_file = models.FileField(upload_to='documents/')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    xml_content = models.TextField(blank=True, null=True)
    error_message = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)
```

### 3. Settings Configuration
**File:** `core/settings.py`

```python
# Add to INSTALLED_APPS
INSTALLED_APPS = [
    # ... existing apps
    'document_converter',
]

# OpenAI Configuration
OPENAI_API_KEY = "your-openai-api-key-here"

# Celery Configuration (for future async processing)
CELERY_BROKER_URL = 'redis://localhost:6379/0'
CELERY_RESULT_BACKEND = 'redis://localhost:6379/0'
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TIMEZONE = TIME_ZONE
```

### 4. URL Configuration
**File:** `core/urls.py`
```python
urlpatterns = [
    # ... existing URLs
    path('document_converter/', include("document_converter.urls"))
]
```

**File:** `document_converter/urls.py`
```python
urlpatterns = [
    path('upload/', DocumentUploadAPIView.as_view(), name='document_upload'),
    path('status/<uuid:conversion_id>/', ConversionStatusAPIView.as_view(), name='conversion_status'),
    path('download/<uuid:conversion_id>/', DownloadXMLAPIView.as_view(), name='download_xml'),
    path('xml/<uuid:conversion_id>/', GetXMLContentAPIView.as_view(), name='get_xml_content'),
]
```

## Frontend Setup

### 1. New Page Component
**File:** `src/app/(application)/document-converter/page.js`

A complete React component with:
- Drag-and-drop file upload
- Progress tracking
- XML preview
- Download functionality
- Error handling

### 2. Navigation Menu Update
**File:** `src/generic/components/sideBar/index.js`

Added new menu item:
```javascript
{
  id: 4,
  logoFocus: DocumentConverterFocus,
  logoUnfocus: DocumentConverterUnfocus,
  title: "Document Converter",
  path: "/document-converter",
}
```

### 3. New Icons
Created SVG icons:
- `public/assets/icons/document.svg`
- `public/assets/icons/documentFocus.svg`

## Configuration

### Environment Variables
**File:** `.env`
```bash
# OpenAI API Key
OPENAI_API_KEY=your-openai-api-key-here
```

### Database Migration
```bash
python manage.py makemigrations document_converter
python manage.py migrate
```

## API Documentation

### Base URL
```
http://localhost:8000/document_converter/
```

### Authentication
No authentication required for any endpoints.

### Endpoints

#### 1. Upload Document
**Endpoint:** `POST /upload/`

**Description:** Upload a DOCX or PDF document for conversion to XML.

**Request:**
- Method: POST
- Content-Type: multipart/form-data
- Body: Form data with file field

**Parameters:**
```javascript
{
  "file": File // DOCX or PDF file (required)
}
```

**Sample Request (JavaScript):**
```javascript
const formData = new FormData();
formData.append('file', selectedFile);

const response = await axios.post(
  'http://localhost:8000/document_converter/upload/',
  formData,
  {
    headers: {
      'Content-Type': 'multipart/form-data',
    },
  }
);
```

**Response:**
```json
{
  "conversion_id": "123e4567-e89b-12d3-a456-426614174000",
  "filename": "sample_document.docx",
  "status": "completed",
  "message": "File processed successfully."
}
```

**Error Response:**
```json
{
  "error": "Only DOCX and PDF files are supported"
}
```

#### 2. Check Conversion Status
**Endpoint:** `GET /status/<conversion_id>/`

**Description:** Check the status of a document conversion.

**Parameters:**
- `conversion_id` (UUID): The conversion ID returned from upload

**Sample Request:**
```bash
curl http://localhost:8000/document_converter/status/123e4567-e89b-12d3-a456-426614174000/
```

**Response:**
```json
{
  "conversion_id": "123e4567-e89b-12d3-a456-426614174000",
  "filename": "sample_document.docx",
  "status": "completed",
  "created_at": "2025-07-06T12:00:00Z",
  "updated_at": "2025-07-06T12:01:30Z",
  "xml_available": true
}
```

**Status Values:**
- `pending`: Conversion queued
- `processing`: Currently being processed
- `completed`: Successfully converted
- `failed`: Conversion failed

#### 3. Get XML Content
**Endpoint:** `GET /xml/<conversion_id>/`

**Description:** Retrieve the generated XML content for preview.

**Sample Request:**
```bash
curl http://localhost:8000/document_converter/xml/123e4567-e89b-12d3-a456-426614174000/
```

**Response:**
```json
{
  "conversion_id": "123e4567-e89b-12d3-a456-426614174000",
  "filename": "sample_document.docx",
  "xml_content": "<html label=\"intro\">\n<radio label=\"Q1\">\n  <title>Sample question</title>\n  <row label=\"r1\" value=\"1\">Yes</row>\n  <row label=\"r2\" value=\"2\">No</row>\n</radio>\n<suspend/>\n</html>",
  "status": "completed"
}
```

#### 4. Download XML File
**Endpoint:** `GET /download/<conversion_id>/`

**Description:** Download the generated XML as a file.

**Sample Request:**
```bash
curl -O http://localhost:8000/document_converter/download/123e4567-e89b-12d3-a456-426614174000/
```

**Response:**
- Content-Type: application/xml
- Content-Disposition: attachment; filename="sample_document.xml"
- Body: XML file content

## File Structure

### Backend Files Added/Modified
```
demokrito-DEV-backend/
├── core/
│   ├── settings.py (modified)
│   ├── urls.py (modified)
│   ├── celery.py (new)
│   └── __init__.py (modified)
├── document_converter/ (new app)
│   ├── __init__.py
│   ├── admin.py
│   ├── apps.py
│   ├── models.py
│   ├── views.py
│   ├── urls.py
│   ├── tasks.py
│   ├── document_processor.py
│   └── migrations/
└── .env (modified)
```

### Frontend Files Added/Modified
```
demokrito-DEV-Frontend/
├── src/
│   ├── app/(application)/
│   │   └── document-converter/
│   │       └── page.js (new)
│   └── generic/components/sideBar/
│       └── index.js (modified)
├── public/assets/icons/
│   ├── document.svg (new)
│   └── documentFocus.svg (new)
└── package.json (modified)
```

## Running the Application

### 1. Backend Setup
```bash
# Navigate to backend directory
cd demokrito-DEV-backend

# Activate virtual environment
source ../demokrito_env/bin/activate  # Linux/Mac
# or
..\demokrito_env\Scripts\activate  # Windows

# Install new dependencies
pip install python-docx PyPDF2 openai celery redis

# Run migrations
python manage.py makemigrations document_converter
python manage.py migrate

# Start Django server
python manage.py runserver
```

### 2. Frontend Setup
```bash
# Navigate to frontend directory
cd demokrito-DEV-Frontend

# Install new dependencies
npm install react-dropzone @tabler/icons-react --legacy-peer-deps

# Start development server
npm run dev
```

### 3. Access the Application
- Frontend: http://localhost:3000
- Backend API: http://localhost:8000
- Document Converter: http://localhost:3000/document-converter

## Core Features

### Document Processing Pipeline
1. **File Upload**: Validates file type (DOCX/PDF only)
2. **Text Extraction**: Preserves formatting, numbering, tables
3. **AI Processing**: Multi-phase OpenAI GPT-4 conversion
4. **XML Generation**: Structured survey-compatible output
5. **Storage**: Database storage with status tracking

### AI Processing Rules
The system implements sophisticated rules for:
- Section heading and label assignment
- Question block structure
- Answer row formatting
- Grid/matrix question handling
- Ranking and selection questions
- Text formatting preservation

### Error Handling
- File type validation
- OpenAI API error handling
- Quota management
- User-friendly error messages
- Graceful fallbacks

## Security Considerations
- File type validation
- File size limits (handled by Django settings)
- No authentication required (as per requirements)
- Secure file storage
- API key protection

## Future Enhancements
- Async processing with Celery (code prepared but commented)
- Batch processing
- Additional file format support
- Advanced XML customization options
- User authentication integration

---

**Note:** Demo mode and OpenAI status checking features have been commented out for production but can be easily re-enabled for testing purposes.
