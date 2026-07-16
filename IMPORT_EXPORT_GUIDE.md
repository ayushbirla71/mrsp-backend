# Django Import-Export Configuration Guide

## Overview

This document provides comprehensive information about the Django Import-Export functionality configured for the Menu and Company models in the Demokrito MRSP project.

## Configured Models

### 1. Menu Model Import-Export
- **Admin Class**: `MenuAdmin`
- **Resource Class**: `MenuResource`
- **Supported Formats**: CSV, Excel (XLSX), JSON, YAML, TSV, ODS

### 2. Company Model Import-Export
- **Admin Class**: `CompanyAdmin`
- **Resource Class**: `CompanyResource`
- **Supported Formats**: CSV, Excel (XLSX), JSON, YAML, TSV, ODS

## Features Implemented

### Menu Model Features
✅ **Export Fields**: id, name, slug, backend_url, frontend_url, logo_focus, logo_un_focus, active, created, modified
✅ **Import Fields**: All fields except timestamps (created/modified are auto-generated)
✅ **Active Status Conversion**: Converts between integer (1/0) and human-readable (Active/Inactive)
✅ **Skip Unchanged Records**: Only imports records that have changed
✅ **Import Validation**: Validates data before import
✅ **Error Reporting**: Detailed import/export reports

### Company Model Features
✅ **Export Fields**: id, name, address, xml_count, used_xml_count, menus
✅ **Many-to-Many Support**: Handles menu relationships with pipe separator (|)
✅ **Data Validation**: Ensures xml_count and used_xml_count are integers
✅ **Skip Unchanged Records**: Only imports records that have changed
✅ **Relationship Handling**: Automatically links menus by name
✅ **Error Reporting**: Detailed import/export reports

## Admin Interface Enhancements

### Menu Admin
- **Organized Fieldsets**: Basic Info, URLs, Logo Settings, Timestamps
- **Enhanced List Display**: Shows all key fields with filtering
- **Search Functionality**: Search by name, slug, backend_url
- **Import/Export Buttons**: Prominent buttons in admin interface
- **Readonly Fields**: Timestamps are readonly to prevent manual editing

### Company Admin
- **Organized Fieldsets**: Company Info, XML Quota, Menu Access
- **Enhanced List Display**: Shows menu count and key company data
- **Filter Horizontal**: Better UI for selecting multiple menus
- **Search Functionality**: Search by name, ID, address
- **Custom Methods**: Shows count of associated menus

## Usage Instructions

### Exporting Data

1. **Access Admin Interface**:
   ```
   http://127.0.0.1:8001/admin/
   ```

2. **Navigate to Model**:
   - For Menus: `Accounts > Menus`
   - For Companies: `Accounts > Companies`

3. **Export Process**:
   - Click "Export" button on the model list page
   - Select desired format (CSV, Excel, JSON, etc.)
   - Click "Export" to download file

### Importing Data

1. **Prepare Data File**:
   - Use sample files in `sample_data/` directory
   - Ensure proper column headers
   - Follow data format requirements

2. **Import Process**:
   - Click "Import" button on the model list page
   - Select your data file
   - Choose file format
   - Preview import results
   - Confirm import if no errors

## Data Format Requirements

### Menu CSV Format
```csv
id,name,slug,backend_url,frontend_url,logo_focus,logo_un_focus,active
1,Dashboard,dashboard,/dashboard/,/dashboard,dashboard_focus.png,dashboard_unfocus.png,Active
```

**Field Requirements**:
- `id`: Integer (optional for new records)
- `name`: String, unique, required
- `slug`: String, optional
- `backend_url`: String, optional
- `frontend_url`: String, optional
- `logo_focus`: String, optional
- `logo_un_focus`: String, optional
- `active`: "Active" or "Inactive" (converts to 1/0)

### Company CSV Format
```csv
id,name,address,xml_count,used_xml_count,menus
1,Acme Corp,"123 Business St, NY",1000,250,Dashboard|Documents|Reports
```

**Field Requirements**:
- `id`: Integer (optional for new records)
- `name`: String, unique, required
- `address`: String, optional
- `xml_count`: Integer, defaults to 0
- `used_xml_count`: Integer, defaults to 0
- `menus`: Menu names separated by pipe (|), optional

## Sample Data Files

### Menu Sample (`sample_data/menu_sample.csv`)
Contains 5 sample menu records with various configurations for testing import functionality.

### Company Sample (`sample_data/company_sample.csv`)
Contains 5 sample company records with different menu associations and XML quotas.

## Error Handling

### Common Import Errors
1. **Duplicate Names**: Menu/Company names must be unique
2. **Invalid Active Status**: Use "Active" or "Inactive" for menus
3. **Invalid Menu References**: Menu names in company import must exist
4. **Invalid Integer Values**: xml_count and used_xml_count must be numbers

### Error Resolution
- **Preview Mode**: Always preview imports before confirming
- **Error Reports**: Check detailed error messages in import results
- **Data Validation**: Fix data format issues before re-importing
- **Rollback**: Use Django admin history to revert changes if needed

## Advanced Features

### Skip Unchanged Records
- Only imports records that have actually changed
- Improves performance for large datasets
- Prevents unnecessary database updates

### Import ID Fields
- Uses `id` field to identify existing records
- Allows updates to existing records
- Creates new records when ID not found

### Many-to-Many Relationships
- Handles complex menu-company relationships
- Uses pipe separator (|) for multiple values
- Automatically creates relationships during import

## Security Considerations

### Access Control
- Import/Export functionality requires admin access
- Only superusers can perform bulk operations
- All operations are logged in Django admin history

### Data Validation
- All imported data is validated before saving
- Invalid records are rejected with detailed error messages
- Existing data integrity is maintained

## Performance Tips

### Large Datasets
- Use CSV format for better performance
- Import in smaller batches for very large files
- Monitor server resources during import operations

### Export Optimization
- Filter data before export to reduce file size
- Use appropriate format for intended use
- Consider database performance for large exports

## Troubleshooting

### Common Issues
1. **Import Button Missing**: Check if `import_export` is in INSTALLED_APPS
2. **Format Not Supported**: Ensure file format matches selected option
3. **Permission Denied**: Verify admin user has proper permissions
4. **Memory Issues**: Break large imports into smaller batches

### Debug Steps
1. Check Django logs for detailed error messages
2. Verify data format matches expected structure
3. Test with small sample files first
4. Use preview mode to identify issues before import

## Production Considerations

### Backup Strategy
- Always backup database before large imports
- Test import process in staging environment
- Keep original data files for rollback purposes

### Monitoring
- Monitor import/export operations in production
- Set up alerts for failed operations
- Log all bulk operations for audit purposes

This configuration provides a robust, user-friendly import-export system for managing Menu and Company data efficiently through the Django admin interface.
