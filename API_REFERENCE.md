# Document Converter API Reference

## Base Information
- **Base URL:** `http://localhost:8000/document_converter/`
- **Authentication:** None required
- **Content Types:** JSON responses, multipart/form-data for uploads
- **Rate Limiting:** None implemented

## API Endpoints

### 1. Document Upload API

#### Endpoint
```
POST /document_converter/upload/
```

#### Description
Uploads a document (DOCX or PDF) and processes it to generate XML output using OpenAI GPT-4.

#### Request Headers
```
Content-Type: multipart/form-data
```

#### Request Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| file | File | Yes | DOCX or PDF document to convert |

#### File Constraints
- **Supported formats:** .docx, .pdf
- **Max file size:** Default Django limit (2.5MB, configurable)
- **File validation:** Server-side extension and MIME type checking

#### Sample Requests

**JavaScript (Axios):**
```javascript
const formData = new FormData();
formData.append('file', document.getElementById('fileInput').files[0]);

try {
  const response = await axios.post(
    'http://localhost:8000/document_converter/upload/',
    formData,
    {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
      timeout: 300000, // 5 minutes timeout
    }
  );
  console.log('Upload successful:', response.data);
} catch (error) {
  console.error('Upload failed:', error.response.data);
}
```

**cURL:**
```bash
curl -X POST \
  http://localhost:8000/document_converter/upload/ \
  -H 'Content-Type: multipart/form-data' \
  -F 'file=@/path/to/document.docx'
```

**Python (requests):**
```python
import requests

url = 'http://localhost:8000/document_converter/upload/'
files = {'file': open('/path/to/document.docx', 'rb')}

response = requests.post(url, files=files)
print(response.json())
```

#### Success Response
**Status Code:** `201 Created`

```json
{
  "conversion_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "filename": "survey_document.docx",
  "status": "completed",
  "message": "File processed successfully."
}
```

#### Error Responses

**Invalid File Type (400 Bad Request):**
```json
{
  "error": "Only DOCX and PDF files are supported"
}
```

**No File Provided (400 Bad Request):**
```json
{
  "error": "No file provided"
}
```

**Processing Error (500 Internal Server Error):**
```json
{
  "error": "OpenAI API quota exceeded. This means:\n1. Your OpenAI account has reached its usage limit\n2. Your billing method may need to be updated\n3. You may need to add credits to your account\n\nPlease check your OpenAI account at https://platform.openai.com/account/billing\nFor now, you can use Demo Mode to test the functionality."
}
```

### 2. Conversion Status API

#### Endpoint
```
GET /document_converter/status/<conversion_id>/
```

#### Description
Retrieves the current status and metadata of a document conversion.

#### URL Parameters
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| conversion_id | UUID | Yes | Unique identifier returned from upload |

#### Sample Requests

**JavaScript:**
```javascript
const conversionId = 'a1b2c3d4-e5f6-7890-abcd-ef1234567890';
const response = await axios.get(
  `http://localhost:8000/document_converter/status/${conversionId}/`
);
```

**cURL:**
```bash
curl http://localhost:8000/document_converter/status/a1b2c3d4-e5f6-7890-abcd-ef1234567890/
```

#### Success Response
**Status Code:** `200 OK`

```json
{
  "conversion_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "filename": "survey_document.docx",
  "status": "completed",
  "created_at": "2025-07-06T14:30:00.123456Z",
  "updated_at": "2025-07-06T14:31:45.789012Z",
  "xml_available": true
}
```

#### Status Values
| Status | Description |
|--------|-------------|
| `pending` | Document uploaded, waiting to be processed |
| `processing` | Currently being converted by AI |
| `completed` | Successfully converted to XML |
| `failed` | Conversion failed (check error_message) |

#### Error Response for Failed Conversion
```json
{
  "conversion_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "filename": "survey_document.docx",
  "status": "failed",
  "created_at": "2025-07-06T14:30:00.123456Z",
  "updated_at": "2025-07-06T14:31:45.789012Z",
  "error_message": "Document processing failed: Error extracting text from PDF"
}
```

### 3. XML Content API

#### Endpoint
```
GET /document_converter/xml/<conversion_id>/
```

#### Description
Retrieves the generated XML content for preview or programmatic use.

#### Sample Requests

**JavaScript:**
```javascript
const response = await axios.get(
  `http://localhost:8000/document_converter/xml/${conversionId}/`
);
const xmlContent = response.data.xml_content;
```

**cURL:**
```bash
curl http://localhost:8000/document_converter/xml/a1b2c3d4-e5f6-7890-abcd-ef1234567890/
```

#### Success Response
**Status Code:** `200 OK`

```json
{
  "conversion_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "filename": "survey_document.docx",
  "xml_content": "<html label=\"intro\">\n<radio label=\"Q1\">\n  <title><b>usresident</b> Do you currently reside in the United States?</title>\n  <row label=\"r1\" value=\"1\">Yes (1)</row>\n  <row label=\"r2\" value=\"2\">No (2)</row>\n</radio>\n<suspend/>\n\n<text label=\"Q2\">\n  <title>Please provide additional comments:</title>\n</text>\n<suspend/>\n</html>",
  "status": "completed"
}
```

#### Error Responses

**Conversion Not Complete (400 Bad Request):**
```json
{
  "error": "Conversion not completed yet"
}
```

**No XML Content (404 Not Found):**
```json
{
  "error": "No XML content available"
}
```

### 4. Download XML API

#### Endpoint
```
GET /document_converter/download/<conversion_id>/
```

#### Description
Downloads the generated XML as a file attachment.

#### Sample Requests

**JavaScript (File Download):**
```javascript
const response = await axios.get(
  `http://localhost:8000/document_converter/download/${conversionId}/`,
  {
    responseType: 'blob',
  }
);

const blob = new Blob([response.data], { type: 'application/xml' });
const url = window.URL.createObjectURL(blob);
const link = document.createElement('a');
link.href = url;
link.download = 'converted_document.xml';
document.body.appendChild(link);
link.click();
document.body.removeChild(link);
window.URL.revokeObjectURL(url);
```

**cURL (Save to File):**
```bash
curl -o converted_document.xml \
  http://localhost:8000/document_converter/download/a1b2c3d4-e5f6-7890-abcd-ef1234567890/
```

#### Success Response
**Status Code:** `200 OK`
**Headers:**
```
Content-Type: application/xml
Content-Disposition: attachment; filename="survey_document.xml"
```

**Body:** XML file content

#### Sample XML Output
```xml
<html label="intro">
<radio label="S1">
  <title><b>usresident</b> Do you currently reside in the United States?</title>
  <row label="r1" value="1">Yes (1)</row>
  <row label="r2" value="2">No (2)</row>
</radio>
<suspend/>

<checkbox label="Q2" atleast="1">
  <title>Which of the following best describes your current employment status? (Select all that apply)</title>
  <row label="r1">Employed full-time</row>
  <row label="r2">Employed part-time</row>
  <row label="r3">Self-employed</row>
  <row label="r4">Unemployed</row>
  <row label="r5">Student</row>
  <row label="r6">Retired</row>
</checkbox>
<suspend/>

<text label="Q3">
  <title>Please provide any additional comments:</title>
</text>
<suspend/>
</html>
```

## Error Handling

### HTTP Status Codes
| Code | Description |
|------|-------------|
| 200 | Success |
| 201 | Created (successful upload) |
| 400 | Bad Request (validation error) |
| 402 | Payment Required (OpenAI quota exceeded) |
| 404 | Not Found (invalid conversion ID) |
| 500 | Internal Server Error (processing error) |

### Common Error Scenarios

1. **File Type Validation:**
   - Only .docx and .pdf files accepted
   - MIME type checking performed

2. **OpenAI API Issues:**
   - Quota exceeded
   - API key invalid
   - Service unavailable

3. **Document Processing Errors:**
   - Corrupted files
   - Password-protected documents
   - Unsupported document features

## Integration Examples

### Complete Workflow Example
```javascript
class DocumentConverter {
  constructor(baseUrl = 'http://localhost:8000/document_converter') {
    this.baseUrl = baseUrl;
  }

  async uploadDocument(file) {
    const formData = new FormData();
    formData.append('file', file);

    const response = await axios.post(`${this.baseUrl}/upload/`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' }
    });

    return response.data.conversion_id;
  }

  async checkStatus(conversionId) {
    const response = await axios.get(`${this.baseUrl}/status/${conversionId}/`);
    return response.data;
  }

  async getXmlContent(conversionId) {
    const response = await axios.get(`${this.baseUrl}/xml/${conversionId}/`);
    return response.data.xml_content;
  }

  async downloadXml(conversionId, filename = 'converted.xml') {
    const response = await axios.get(`${this.baseUrl}/download/${conversionId}/`, {
      responseType: 'blob'
    });

    const blob = new Blob([response.data], { type: 'application/xml' });
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    link.click();
    window.URL.revokeObjectURL(url);
  }
}

// Usage
const converter = new DocumentConverter();
const conversionId = await converter.uploadDocument(file);
const status = await converter.checkStatus(conversionId);
if (status.status === 'completed') {
  await converter.downloadXml(conversionId);
}
```

## Rate Limiting & Performance

### Current Limitations
- No rate limiting implemented
- Synchronous processing (may take 30-60 seconds for large documents)
- Single file processing only

### Recommended Usage
- Files under 10MB for optimal performance
- Allow 30-60 seconds for processing time
- Implement client-side timeout handling (5+ minutes)

### Future Enhancements
- Async processing with WebSocket updates
- Batch processing capabilities
- Rate limiting implementation
- Progress tracking during conversion
