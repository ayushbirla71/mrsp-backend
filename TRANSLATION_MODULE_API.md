# Translation Module API Documentation

The translation_module provides comprehensive file translation capabilities using Google Translate. It supports Excel (.xlsx, .xls) and CSV files with async processing and automatic fallback to synchronous processing.

## Features

✅ **Multi-format Support** - Excel (.xlsx, .xls) and CSV files  
✅ **25+ Languages** - Auto-detect source language  
✅ **Async Processing** - Background translation with Celery  
✅ **Fallback Mode** - Works without Redis/Celery  
✅ **Progress Tracking** - Monitor translation progress  
✅ **Error Handling** - Detailed error reporting  
✅ **File Overwrite** - Saves translated content to original file  
✅ **Download Support** - Download translated files  

## API Endpoints

### 1. Upload & Translate File

**Endpoint:** `POST /translation/`

**Description:** Upload a file and start translation process

```bash
curl -X POST "http://localhost:8000/translation/" \
  -H "Accept: application/json" \
  -F "uploaded_file=@/path/to/your/file.xlsx" \
  -F "source_language=auto" \
  -F "target_language=en"
```

**Parameters:**
- `uploaded_file` (required) - Excel or CSV file
- `source_language` (optional) - Source language code (default: 'auto')
- `target_language` (optional) - Target language code (default: 'en')
- `original_filename` (optional) - Custom filename

**Response:**
```json
{
  "id": "123e4567-e89b-12d3-a456-426614174000",
  "original_filename": "sample.xlsx",
  "file_type": ".xlsx",
  "status": "pending",
  "source_language": "auto",
  "target_language": "en",
  "total_cells_count": 0,
  "translated_cells_count": 0,
  "error_cells_count": 0,
  "processing_time": 0.0,
  "success_percentage": 0,
  "created_at": "2025-01-23T10:30:00Z"
}
```

### 2. List All Translations

**Endpoint:** `GET /translation/`

**Description:** Get paginated list of all translations with filtering

```bash
# Basic list
curl -X GET "http://localhost:8000/translation/" \
  -H "Content-Type: application/json"

# With filters
curl -X GET "http://localhost:8000/translation/?status=completed&target_language=en&search=sample" \
  -H "Content-Type: application/json"
```

**Query Parameters:**
- `status` - Filter by status (pending, processing, completed, failed)
- `source_language` - Filter by source language
- `target_language` - Filter by target language
- `search` - Search by filename
- `page` - Page number
- `page_size` - Items per page (max 100)

### 3. Get Translation Details

**Endpoint:** `GET /translation/{id}/`

```bash
curl -X GET "http://localhost:8000/translation/123e4567-e89b-12d3-a456-426614174000/" \
  -H "Content-Type: application/json"
```

### 4. Update Translation Settings

**Endpoint:** `PUT /translation/{id}/`

```bash
curl -X PUT "http://localhost:8000/translation/123e4567-e89b-12d3-a456-426614174000/" \
  -H "Content-Type: application/json" \
  -d '{
    "source_language": "es",
    "target_language": "fr"
  }'
```

### 5. Retranslate File

**Endpoint:** `POST /translation/{id}/retranslate/`

**Description:** Retranslate file with new settings

```bash
curl -X POST "http://localhost:8000/translation/123e4567-e89b-12d3-a456-426614174000/retranslate/" \
  -H "Content-Type: application/json" \
  -d '{
    "source_language": "auto",
    "target_language": "es"
  }'
```

### 6. Download Translated File

**Endpoint:** `GET /translation/{id}/download/`

**Description:** Download the translated file

```bash
curl -X GET "http://localhost:8000/translation/123e4567-e89b-12d3-a456-426614174000/download/" \
  --output "translated_file.xlsx"
```

### 7. Delete Translation

**Endpoint:** `DELETE /translation/{id}/`

```bash
curl -X DELETE "http://localhost:8000/translation/123e4567-e89b-12d3-a456-426614174000/" \
  -H "Content-Type: application/json"
```

### 8. Check Task Status

**Endpoint:** `GET /translation/task-status/{task_id}/`

```bash
curl -X GET "http://localhost:8000/translation/task-status/celery-task-id-12345/" \
  -H "Content-Type: application/json"
```

### 9. Get Supported Languages

**Endpoint:** `GET /translation/languages/`

```bash
curl -X GET "http://localhost:8000/translation/languages/" \
  -H "Content-Type: application/json"
```

**Response:**
```json
{
  "supported_languages": [
    {"code": "auto", "name": "Auto Detect"},
    {"code": "en", "name": "English"},
    {"code": "es", "name": "Spanish"},
    {"code": "fr", "name": "French"},
    {"code": "hi", "name": "Hindi"},
    ...
  ],
  "total_languages": 23
}
```

## Supported Languages

| Code | Language | Code | Language |
|------|----------|------|----------|
| auto | Auto Detect | en | English |
| es | Spanish | fr | French |
| de | German | it | Italian |
| pt | Portuguese | ru | Russian |
| ja | Japanese | ko | Korean |
| zh | Chinese | ar | Arabic |
| hi | Hindi | bn | Bengali |
| ur | Urdu | ta | Tamil |
| te | Telugu | ml | Malayalam |
| kn | Kannada | gu | Gujarati |
| pa | Punjabi | mr | Marathi |
| or | Odia | as | Assamese |

## Translation Process

1. **File Upload** - File is uploaded and validated
2. **Language Detection** - Source language auto-detected if needed
3. **Cell Processing** - Each cell is translated individually
4. **Error Handling** - Failed translations are marked with error messages
5. **File Overwrite** - Translated content replaces original file
6. **Statistics** - Success rates and processing time calculated

## File Processing Details

### What Gets Translated:
- ✅ All text content in cells
- ✅ Headers and data rows
- ✅ Multiple sheets (Excel files)

### What Doesn't Get Translated:
- ❌ Empty cells (preserved as-is)
- ❌ Formulas (preserved as-is)
- ❌ Numbers (preserved as-is)

### Error Handling:
- Translation errors are marked as "Translation Error: [reason]"
- Empty cells are preserved
- Processing continues even if some cells fail

## Response Status Codes

- **200** - Success
- **201** - Created (file uploaded)
- **204** - No Content (deleted)
- **400** - Bad Request (validation error)
- **404** - Not Found
- **500** - Internal Server Error

## Example Workflow

```bash
# 1. Upload file for translation
curl -X POST "http://localhost:8000/translation/" \
  -F "uploaded_file=@sample.xlsx" \
  -F "target_language=es"

# Response: {"id": "abc-123", "status": "pending", ...}

# 2. Check translation progress
curl -X GET "http://localhost:8000/translation/abc-123/"

# 3. Download translated file when completed
curl -X GET "http://localhost:8000/translation/abc-123/download/" \
  --output "translated_sample.xlsx"
```

## Notes

- **File Overwrite**: The original uploaded file is overwritten with translated content
- **Rate Limiting**: Small delays between translations to avoid API limits
- **Async Processing**: Uses Celery when available, falls back to sync processing
- **Large Files**: Files with 5000+ characters per cell are truncated
- **Memory Efficient**: Processes files cell by cell to handle large datasets
