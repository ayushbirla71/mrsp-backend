# Document Converter - Quick Start Guide

## 🚀 Quick Setup (5 Minutes)

### Prerequisites
- Python 3.8+
- Node.js 16+
- Django project running
- OpenAI API key

### 1. Backend Setup
```bash
# Install dependencies
pip install python-docx PyPDF2 openai

# Add to settings.py
INSTALLED_APPS = [
    # ... existing apps
    'document_converter',
]
OPENAI_API_KEY = "your-openai-api-key"

# Run migrations
python manage.py makemigrations document_converter
python manage.py migrate

# Add to main urls.py
path('document_converter/', include("document_converter.urls"))
```

### 2. Frontend Setup
```bash
# Install dependencies
npm install react-dropzone @tabler/icons-react --legacy-peer-deps

# Add menu item to sidebar (optional)
# File: src/generic/components/sideBar/index.js
```

### 3. Test the API
```bash
# Upload a document
curl -X POST \
  http://localhost:8000/document_converter/upload/ \
  -F 'file=@test_document.docx'

# Check status
curl http://localhost:8000/document_converter/status/{conversion_id}/

# Download XML
curl -o result.xml \
  http://localhost:8000/document_converter/download/{conversion_id}/
```

## 📋 File Checklist

### New Files Created
```
Backend:
✅ document_converter/models.py
✅ document_converter/views.py
✅ document_converter/urls.py
✅ document_converter/document_processor.py
✅ document_converter/tasks.py
✅ document_converter/migrations/0001_initial.py

Frontend:
✅ src/app/(application)/document-converter/page.js
✅ public/assets/icons/document.svg
✅ public/assets/icons/documentFocus.svg

Documentation:
✅ DOCUMENT_CONVERTER_SETUP.md
✅ API_REFERENCE.md
✅ TECHNICAL_IMPLEMENTATION.md
✅ QUICK_START_GUIDE.md
```

### Modified Files
```
Backend:
✅ core/settings.py (INSTALLED_APPS, OPENAI_API_KEY)
✅ core/urls.py (document_converter URLs)
✅ .env (OPENAI_API_KEY)

Frontend:
✅ src/generic/components/sideBar/index.js (menu item)
✅ package.json (new dependencies)
```

## 🔧 Configuration Summary

### Environment Variables
```bash
# .env file
OPENAI_API_KEY=sk-proj-your-key-here
```

### Django Settings
```python
# core/settings.py additions
INSTALLED_APPS = [..., 'document_converter']
OPENAI_API_KEY = "your-key-here"

# Optional: Celery configuration (commented out)
# CELERY_BROKER_URL = 'redis://localhost:6379/0'
# CELERY_RESULT_BACKEND = 'redis://localhost:6379/0'
```

### Package Dependencies
```bash
# Backend
python-docx==0.8.11
PyPDF2==3.0.1
openai==1.3.0

# Frontend
react-dropzone@14.2.3
@tabler/icons-react@2.44.0
```

## 🌐 API Endpoints Summary

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/upload/` | Upload document for conversion |
| GET | `/status/<id>/` | Check conversion status |
| GET | `/xml/<id>/` | Get XML content |
| GET | `/download/<id>/` | Download XML file |

## 📱 Frontend Usage

### Basic Implementation
```javascript
// Upload file
const formData = new FormData();
formData.append('file', file);
const response = await axios.post('/document_converter/upload/', formData);

// Check status
const status = await axios.get(`/document_converter/status/${conversionId}/`);

// Download result
const xmlResponse = await axios.get(`/document_converter/download/${conversionId}/`, {
  responseType: 'blob'
});
```

### React Component Integration
```javascript
import { useState } from 'react';
import { useDropzone } from 'react-dropzone';

const DocumentUploader = () => {
  const [file, setFile] = useState(null);
  const [status, setStatus] = useState('idle');
  
  const { getRootProps, getInputProps } = useDropzone({
    accept: {
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx'],
      'application/pdf': ['.pdf']
    },
    onDrop: (files) => setFile(files[0])
  });

  return (
    <div {...getRootProps()}>
      <input {...getInputProps()} />
      {/* Upload UI */}
    </div>
  );
};
```

## 🔍 Testing

### Manual Testing
1. Navigate to `/document-converter`
2. Upload a DOCX or PDF file
3. Wait for processing (30-60 seconds)
4. Download the generated XML

### API Testing
```bash
# Test upload
curl -X POST http://localhost:8000/document_converter/upload/ \
  -F 'file=@sample.docx'

# Expected response:
{
  "conversion_id": "uuid-here",
  "filename": "sample.docx",
  "status": "completed",
  "message": "File processed successfully."
}
```

## 🐛 Troubleshooting

### Common Issues

**1. OpenAI API Errors**
```
Error: OpenAI API quota exceeded
Solution: Check billing at https://platform.openai.com/account/billing
```

**2. File Upload Errors**
```
Error: Only DOCX and PDF files are supported
Solution: Ensure file has correct extension and MIME type
```

**3. Import Errors**
```
Error: No module named 'docx'
Solution: pip install python-docx
```

**4. Frontend Compilation Errors**
```
Error: Module not found: react-dropzone
Solution: npm install react-dropzone --legacy-peer-deps
```

### Debug Mode
```python
# Enable detailed logging
import logging
logging.basicConfig(level=logging.DEBUG)

# Check OpenAI API connection
python manage.py shell
>>> from openai import OpenAI
>>> client = OpenAI(api_key="your-key")
>>> response = client.chat.completions.create(...)
```

## 📊 Performance Tips

### Optimization
- Files under 5MB process faster (30-45 seconds)
- DOCX files preserve more formatting than PDF
- Complex documents may take up to 2 minutes

### Monitoring
```python
# Add timing logs
import time
start = time.time()
result = process_document(file_path, file_type)
print(f"Processing took {time.time() - start:.2f} seconds")
```

## 🔒 Security Notes

### File Validation
- Only .docx and .pdf files accepted
- File size limits enforced by Django
- MIME type validation performed

### API Key Security
- Store in environment variables
- Never commit to version control
- Use different keys for dev/prod

## 🚀 Production Deployment

### Environment Setup
```bash
# Production environment variables
export OPENAI_API_KEY="prod-key-here"
export DJANGO_SETTINGS_MODULE="core.settings.production"

# Collect static files
python manage.py collectstatic

# Run with gunicorn
gunicorn core.wsgi:application
```

### File Storage
```python
# Use cloud storage in production
DEFAULT_FILE_STORAGE = 'storages.backends.s3boto3.S3Boto3Storage'
AWS_STORAGE_BUCKET_NAME = 'your-bucket'
```

## 📚 Additional Resources

- **Full Setup Guide:** `DOCUMENT_CONVERTER_SETUP.md`
- **API Reference:** `API_REFERENCE.md`
- **Technical Details:** `TECHNICAL_IMPLEMENTATION.md`
- **OpenAI Documentation:** https://platform.openai.com/docs
- **Django File Uploads:** https://docs.djangoproject.com/en/stable/topics/http/file-uploads/

## 🆘 Support

### Getting Help
1. Check the error logs in Django admin
2. Verify OpenAI API key and quota
3. Test with smaller documents first
4. Check network connectivity to OpenAI

### Common Commands
```bash
# Check Django logs
python manage.py runserver --verbosity=2

# Test OpenAI connection
python manage.py shell -c "from openai import OpenAI; print('OK')"

# Reset database (development only)
python manage.py migrate document_converter zero
python manage.py migrate document_converter
```

---

**🎉 You're all set!** The Document to XML Converter is now ready to use. Upload a document and watch it transform into structured XML format!
