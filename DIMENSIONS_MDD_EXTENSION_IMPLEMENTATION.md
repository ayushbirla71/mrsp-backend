# Dimensions .mdd Extension Implementation

## Summary
Modified the document_converter module to save files with `.mdd` extension when **Dimensions** script type is selected, instead of `.xml`.

## Changes Made

### 1. Database Model (`document_converter/models.py`)
- Added `SCRIPT_TYPE_CHOICES` with 'decipher' and 'dimensions' options
- Added `script_type` field to `DocumentConversion` model (defaults to 'decipher')

### 2. Views (`document_converter/views.py`)
- Modified `DocumentUploadAPIView.post()` to:
  - Extract `script_type` from request data
  - Save `script_type` to the DocumentConversion record
  - Added logging to track script_type values

- Modified `DownloadXMLAPIView.get()` to:
  - Check the `script_type` field
  - Use `.mdd` extension for 'dimensions'
  - Use `.xml` extension for 'decipher'
  - Added logging for debugging

- Modified `GetXMLContentAPIView.get()` to:
  - Include `script_type` in JSON response

- Modified `ConversionStatusAPIView.get()` to:
  - Include `script_type` in JSON response

### 3. Admin Interface (`document_converter/admin.py`)
- Added `script_type` to list display
- Added `script_type` to list filters
- Added `script_type` to fieldsets under "Conversion Settings"

### 4. Database Migration
- Created migration `0006_documentconversion_script_type.py`
- Migration applied successfully

## How It Works

### Upload Flow
1. Frontend sends file with `script_type` parameter in FormData
2. Backend extracts `script_type` from `request.data.get('script_type', 'decipher')`
3. DocumentConversion record is created with the script_type
4. Document is processed using appropriate processor:
   - `decipher` → `decipher_run_pipeline_through_openai()`
   - `dimensions` → `dimension_run_pipeline_through_openai()`

### Download Flow
1. User requests download via `/document_converter/download/<conversion_id>/`
2. Backend retrieves the DocumentConversion record
3. Checks `conversion.script_type`:
   - If `'dimensions'` → filename = `{base_name}.mdd`
   - If `'decipher'` → filename = `{base_name}.xml`
4. Sets `Content-Disposition` header with appropriate filename
5. Returns file with correct extension

## Testing

### Test via Django Shell
```python
from document_converter.models import DocumentConversion

# Check existing records
for c in DocumentConversion.objects.all()[:5]:
    print(f"ID: {c.id}, File: {c.original_filename}, Type: {c.script_type}")

# Test download logic
conversion = DocumentConversion.objects.filter(script_type='dimensions').first()
if conversion:
    import os
    base = os.path.splitext(conversion.original_filename)[0]
    ext = '.mdd' if conversion.script_type == 'dimensions' else '.xml'
    print(f"Download as: {base}{ext}")
```

### Test via API

#### Upload with Dimensions
```bash
curl -X POST http://localhost:8000/document_converter/upload/ \
  -F 'file=@test.docx' \
  -F 'script_type=dimensions'
```

#### Upload with Decipher (default)
```bash
curl -X POST http://localhost:8000/document_converter/upload/ \
  -F 'file=@test.docx' \
  -F 'script_type=decipher'
```

#### Download
```bash
# Get the conversion_id from upload response, then:
curl -O -J http://localhost:8000/document_converter/download/<conversion_id>/
```

The `-J` flag tells curl to use the filename from Content-Disposition header.

### Test via Frontend (JavaScript)
```javascript
// Upload with Dimensions
const formData = new FormData();
formData.append('file', fileInput.files[0]);
formData.append('script_type', 'dimensions');  // Add this line

const response = await axios.post('/document_converter/upload/', formData, {
  headers: { 'Content-Type': 'multipart/form-data' }
});

// Download
const downloadResponse = await axios.get(
  `/document_converter/download/${conversionId}/`,
  { responseType: 'blob' }
);

// The filename will be in the Content-Disposition header
const contentDisposition = downloadResponse.headers['content-disposition'];
const filename = contentDisposition.split('filename=')[1].replace(/"/g, '');
console.log('Downloading as:', filename);  // Should be .mdd for dimensions
```

## Troubleshooting

### Issue: Still downloading as .xml

**Possible Causes:**

1. **Frontend not sending script_type parameter**
   - Check browser DevTools → Network tab
   - Look at the upload request payload
   - Verify `script_type` is included in FormData

2. **Old conversion record**
   - Records created before migration have `script_type='decipher'` by default
   - Upload a new file with `script_type='dimensions'` to test

3. **Server not reloaded**
   - Django dev server should auto-reload
   - If using production server (gunicorn), restart it:
     ```bash
     sudo systemctl restart gunicorn
     ```

4. **Browser caching**
   - Clear browser cache
   - Try in incognito/private mode
   - Hard refresh (Cmd+Shift+R or Ctrl+Shift+R)

### Check Server Logs
```bash
# Look for these log messages:
# - "Received script_type: dimensions"
# - "Created conversion with script_type: dimensions"
# - "Download - Conversion ID: ..., script_type: dimensions"
# - "Using .mdd extension for Dimensions"

tail -f /path/to/django/logs/debug.log
# or check console output if using runserver
```

### Verify Database
```bash
python manage.py shell
```
```python
from document_converter.models import DocumentConversion
# Check the most recent upload
latest = DocumentConversion.objects.latest('created_at')
print(f"Script Type: {latest.script_type}")
```

## Frontend Integration Required

If the frontend is not currently sending the `script_type` parameter, you need to:

1. Add a dropdown/radio button to select script type
2. Include it in the FormData when uploading:

```javascript
const formData = new FormData();
formData.append('file', selectedFile);
formData.append('script_type', selectedScriptType);  // 'decipher' or 'dimensions'
```

## Example Test Records

From the database, we have:
- ID: `5d1f5e72-0b43-4495-9684-86d84a778cac` - Dimensions (should download as `.mdd`)
- ID: `7cd627a1-a7b9-483d-896c-4dc169c6104a` - Decipher (should download as `.xml`)

Test URLs:
- http://localhost:8000/document_converter/download/5d1f5e72-0b43-4495-9684-86d84a778cac/
- http://localhost:8000/document_converter/download/7cd627a1-a7b9-483d-896c-4dc169c6104a/

