# Document Converter - Technical Implementation Guide

## Architecture Overview

The Document to XML Converter follows a multi-layered architecture:

```
Frontend (React) → Backend API (Django) → Document Processor → OpenAI API → XML Output
```

## Core Components

### 1. Document Processing Pipeline

#### File Upload & Validation
**Location:** `document_converter/views.py`

```python
# File type validation
file_extension = os.path.splitext(uploaded_file.name)[1].lower()
if file_extension not in ['.docx', '.pdf']:
    return Response({'error': 'Only DOCX and PDF files are supported'})
```

#### Text Extraction Engine
**Location:** `document_converter/document_processor.py`

**DOCX Processing:**
- Preserves formatting (bold, italic, underline)
- Maintains numbering and bullet points
- Extracts table structures
- Handles complex document layouts

**PDF Processing:**
- Uses PyPDF2 for text extraction
- Basic text extraction (no formatting preservation)
- Page-by-page processing

#### AI Processing Pipeline
**Multi-Phase OpenAI Integration:**

1. **Phase 1: Structure Extraction**
   - Identifies question blocks
   - Extracts section headings
   - Determines question types

2. **Phase 2: Content Processing**
   - Applies formatting rules
   - Handles answer options
   - Processes grid/matrix questions

3. **Phase 3: Validation & Correction**
   - Ensures XML validity
   - Applies final formatting rules
   - Generates compliant output

### 2. AI Processing Rules Engine

#### Rule Categories

**1A. Section Heading and Label Assignment**
```python
# Example rule implementation
if heading_line and starts_with_number(heading_line):
    number = extract_number(heading_line)
    if "screener" in heading_line.lower():
        label = f"S{number}"
    else:
        label = str(number)
```

**1B. Title Construction**
- Excludes section headings from title tags
- Preserves question prompt numbering
- Maintains HTML formatting tags

**1C. Question Block Structure**
- Wraps entire document in `<html label="intro">`
- Inserts comments for each question
- Determines appropriate question tags (radio, checkbox, text, etc.)

#### Advanced Processing Rules

**Grid/Matrix Questions:**
```xml
<radio label="Q1">
  <title>Rate the following items:</title>
  <row label="r1">Item 1</row>
  <row label="r2">Item 2</row>
  <col label="c1" value="1">Excellent</col>
  <col label="c2" value="2">Good</col>
  <col label="c3" value="3">Fair</col>
</radio>
```

**Ranking Questions:**
```xml
<select label="Q2" minRanks="3" optional="1" unique="none,cols" uses="ranksort.5">
  <title>Rank your top 3 preferences:</title>
  <row label="r1">Option A</row>
  <row label="r2">Option B</row>
  <choice label="ch1" value="1">1st Choice</choice>
  <choice label="ch2" value="2">2nd Choice</choice>
</select>
```

### 3. Database Schema

#### DocumentConversion Model
```python
class DocumentConversion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    original_filename = models.CharField(max_length=255)
    file_type = models.CharField(max_length=10)
    uploaded_file = models.FileField(upload_to='documents/')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES)
    xml_content = models.TextField(blank=True, null=True)
    error_message = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)
```

#### Database Indexes
```sql
-- Recommended indexes for performance
CREATE INDEX idx_document_conversion_status ON document_converter_documentconversion(status);
CREATE INDEX idx_document_conversion_created ON document_converter_documentconversion(created_at);
```

### 4. Frontend Architecture

#### Component Structure
```
DocumentConverter/
├── State Management
│   ├── uploadedFile
│   ├── conversionId
│   ├── status
│   ├── xmlContent
│   ├── error
│   └── progress
├── File Upload (react-dropzone)
├── Progress Tracking
├── XML Preview
└── Download Handler
```

#### Key Frontend Features

**Drag & Drop Upload:**
```javascript
const { getRootProps, getInputProps, isDragActive } = useDropzone({
  onDrop,
  accept: {
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx'],
    'application/pdf': ['.pdf']
  },
  maxFiles: 1,
  multiple: false
});
```

**Progress Tracking:**
```javascript
const pollStatus = async (id) => {
  const poll = async () => {
    const response = await axios.get(`/document_converter/status/${id}/`);
    if (response.data.status === 'completed') {
      setStatus('completed');
      fetchXmlContent(id);
    } else if (response.data.status === 'processing') {
      setTimeout(poll, 5000); // Poll every 5 seconds
    }
  };
  poll();
};
```

## Advanced Features

### 1. Error Handling Strategy

#### Backend Error Handling
```python
try:
    xml_content = process_document(file_path, file_type)
except Exception as e:
    if 'insufficient_quota' in str(e):
        user_friendly_error = "OpenAI API quota exceeded..."
    elif 'api_key' in str(e).lower():
        user_friendly_error = "OpenAI API configuration issue..."
    else:
        user_friendly_error = f"Document processing failed: {str(e)}"
```

#### Frontend Error Display
```javascript
{error && (
  <Alert icon={<IconX size={16} />} title="Error" color="red">
    {error}
  </Alert>
)}
```

### 2. File Processing Optimization

#### DOCX Advanced Processing
```python
def extract_docx_with_numbering_and_tables(docx_path):
    # Parse numbering.xml for list formatting
    numId_to_abstract, abstract_to_levels = parse_numbering(docx_path)
    
    # Process document with formatting preservation
    for block in iter_block_items(doc):
        if isinstance(block, DocxParagraph):
            # Handle numbered lists
            numId, ilvl = get_list_info(block)
            # Process formatting
            formatted_text = get_formatted_text(block)
        elif isinstance(block, DocxTable):
            # Extract table data
            process_table_structure(block)
```

#### PDF Processing
```python
def extract_pdf_text(pdf_path):
    with open(pdf_path, 'rb') as file:
        pdf_reader = PyPDF2.PdfReader(file)
        text = ""
        for page in pdf_reader.pages:
            text += page.extract_text() + "\n"
    return text.strip()
```

### 3. OpenAI Integration

#### Client Configuration
```python
def get_openai_client():
    global client
    if client is None:
        client = OpenAI(api_key=settings.OPENAI_API_KEY)
    return client
```

#### Multi-Phase Processing
```python
def run_pipeline_through_openai(survey_text: str, model="gpt-4o"):
    client = get_openai_client()
    
    # Phase 1: Basic structure
    phase1_instructions = "\n".join(RULES_PARTS[:3])
    response1 = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_prompt_step(survey_text, phase1_instructions)}
        ],
        temperature=0
    )
    
    # Additional phases for refinement...
    return final_xml_output
```

## Performance Considerations

### 1. Processing Time Optimization
- **Small documents (< 1MB):** 15-30 seconds
- **Medium documents (1-5MB):** 30-60 seconds
- **Large documents (5-10MB):** 60-120 seconds

### 2. Memory Management
```python
# Efficient file handling
with open(file_path, 'rb') as file:
    # Process in chunks for large files
    chunk_size = 1024 * 1024  # 1MB chunks
```

### 3. Database Optimization
```python
# Efficient queries
conversion = DocumentConversion.objects.select_related().get(id=conversion_id)

# Bulk operations for future batch processing
DocumentConversion.objects.bulk_update(conversions, ['status', 'updated_at'])
```

## Security Implementation

### 1. File Validation
```python
# MIME type checking
import mimetypes
mime_type, _ = mimetypes.guess_type(uploaded_file.name)
allowed_types = [
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'application/pdf'
]
```

### 2. File Storage Security
```python
# Secure file upload path
def secure_upload_path(instance, filename):
    # Generate secure filename
    ext = filename.split('.')[-1]
    filename = f"{uuid.uuid4()}.{ext}"
    return os.path.join('documents', filename)
```

### 3. API Key Protection
```python
# Environment-based configuration
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')
if not OPENAI_API_KEY:
    raise ImproperlyConfigured("OPENAI_API_KEY environment variable is required")
```

## Monitoring & Logging

### 1. Application Logging
```python
import logging
logger = logging.getLogger(__name__)

logger.info(f"Processing document: {conversion.uploaded_file.path}")
logger.error(f"Document processing error: {str(error)}")
```

### 2. Performance Monitoring
```python
import time

start_time = time.time()
xml_content = process_document(file_path, file_type)
processing_time = time.time() - start_time
logger.info(f"Document processed in {processing_time:.2f} seconds")
```

## Future Enhancements

### 1. Async Processing (Prepared)
```python
# Celery task structure (commented out)
@shared_task
def process_document_async(conversion_id):
    # Background processing implementation
    pass
```

### 2. WebSocket Integration
```javascript
// Real-time status updates
const socket = new WebSocket('ws://localhost:8000/ws/conversion/');
socket.onmessage = function(event) {
    const data = JSON.parse(event.data);
    updateConversionStatus(data);
};
```

### 3. Batch Processing
```python
# Multiple file processing
def process_batch(file_list):
    results = []
    for file in file_list:
        result = process_document(file.path, file.type)
        results.append(result)
    return results
```

## Deployment Considerations

### 1. Environment Variables
```bash
# Production settings
OPENAI_API_KEY=your-production-key
DJANGO_SETTINGS_MODULE=core.settings.production
CELERY_BROKER_URL=redis://redis-server:6379/0
```

### 2. File Storage
```python
# Production file storage
if settings.DEBUG:
    # Local development
    MEDIA_ROOT = os.path.join(BASE_DIR, 'media')
else:
    # Production (AWS S3, etc.)
    DEFAULT_FILE_STORAGE = 'storages.backends.s3boto3.S3Boto3Storage'
```

### 3. Scaling Considerations
- Redis for Celery broker in production
- Database connection pooling
- File storage on CDN/cloud storage
- Load balancing for multiple instances

This technical implementation provides a robust, scalable foundation for document-to-XML conversion with AI processing capabilities.



<!-- ---- -->

Excellent! Here's a summary of our testing:

Authentication System (accounts):

✅ Login endpoint works correctly
✅ JWT token generation works
✅ Session management works (detects active sessions)
Document Converter:

✅ /document_converter/all-conversions/ endpoint works
✅ API returns proper JSON response
✅ Authentication is working correctly
Dashboard:

✅ /dashboard/api/v1/dashboard/count/ endpoint works
✅ Returns proper data structure
✅ Authentication is working correctly
Note: Still has references to survey_forms in the response data