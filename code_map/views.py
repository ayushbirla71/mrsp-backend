"""Views for Code Map APIs"""
import threading
import uuid as uuid_lib
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.shortcuts import get_object_or_404

from .models import CodebookUpload, MappedResponses, CodeMapReport
from .serializers import (
    CodebookUploadSerializer,
    CodebookGenerateSerializer,
    MappedResponsesSerializer,
    MappingGenerateSerializer,
    CodebookUpdateSerializer,
    CodebookCategoryUpdateSerializer,
    MappedResponseUpdateSerializer,
    SingleMappedResponseUpdateSerializer,
    CodeMapReportSerializer,
    CodeMapReportSummarySerializer,
)
from .services import generate_codebook, map_responses_to_codebook, generate_report
from accounts.client.v1.utils.auth_utils import CustomAuthentication
from accounts.models import CountConfiguration
from django.db.models import F

class CodebookGenerateAPIView(APIView):
    """POST /api/code-map/generate/ - Upload Excel and generate codebook"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def post(self, request):

        user = request.user
        if not user or not user.is_authenticated:
            print(user , "------user no details")
            return Response(
                {"error": "Authentication required"},
                status=status.HTTP_401_UNAUTHORIZED
            )
        
        print(user , "------user details")

        # Check if user is superuser/superadmin - allow unlimited processing
        if not (user.is_superuser or user.user_type == "ADMIN"):
            # Check user's company and remaining XML count for regular users
            if not hasattr(user, 'company') or not user.company:
                return Response(
                    {"error": "User is not associated with any company"},
                    status=status.HTTP_400_BAD_REQUEST
                )

            company = user.company
            count_config = (
                CountConfiguration.objects
                .filter(company=company, menu__name='kritoCoder')
                .only('total_count', 'count_used')
                .first()
            )

            if not count_config:
                raise ValueError("CountConfiguration not found for kritoCoder")

            remaining_count = max(
                0,
                (count_config.total_count or 0) - (count_config.count_used or 0)
            )
            
            if remaining_count <= 0:
                return Response(
                    {
                        "error": "Document conversion limit exceeded",
                        "message": f"Your company has used all {count_config.total_count} XML conversions. Please contact support to increase your limit.",
                        "xml_count": count_config.total_count,
                        "used_xml_count": count_config.count_used,
                        "remaining_count": 0
                    },
                    status=status.HTTP_403_FORBIDDEN
                )
        else:
            # For superuser/admin, set unlimited remaining count
            remaining_count = 999999
            
        serializer = CodebookGenerateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        uploaded_file = serializer.validated_data['uploaded_file']
        response_column = serializer.validated_data['response_column']

        # Generate unique codebook_id
        codebook_id = f"CB_{uuid_lib.uuid4().hex[:12]}"

        # Create CodebookUpload record
        codebook_upload = CodebookUpload.objects.create(
            codebook_id=codebook_id,
            uploaded_file=uploaded_file,
            original_filename=uploaded_file.name,
            response_column=response_column,
            created_by=request.user,
            status='pending'
        )

        # Start background processing
        thread = threading.Thread(
            target=self._process_codebook,
            args=(codebook_upload.id,)
        )
        thread.start()

        return Response({
            'id': str(codebook_upload.id),
            'codebook_id': codebook_id,
            'status': 'pending',
            'message': 'Codebook generation started',
            'remaining_conversions': remaining_count - 1 if not (user.is_superuser or user.user_type == "ADMIN") else "unlimited"
        }, status=status.HTTP_201_CREATED)

    def _process_codebook(self, upload_id):
        """Background task to generate codebook"""
        try:
            codebook_upload = CodebookUpload.objects.get(id=upload_id)
            codebook_upload.status = 'processing'
            codebook_upload.save()

            # Generate codebook
            flat_output = generate_codebook(
                file_path=codebook_upload.uploaded_file.path,
                response_column=codebook_upload.response_column,
                codebook_id=codebook_upload.codebook_id
            )

            # Save to database
            codebook_upload.codebook_json = flat_output
            codebook_upload.status = 'completed'
            codebook_upload.save()

                       # Increment company's used XML count only for regular users (not superuser/admin)
            if (codebook_upload.created_by and 
                not (codebook_upload.created_by.is_superuser or codebook_upload.created_by.user_type == "ADMIN") and
                hasattr(codebook_upload.created_by, 'company') and codebook_upload.created_by.company):
                company = codebook_upload.created_by.company
                updated = (
                    CountConfiguration.objects
                    .filter(company=company, menu__name='kritoCoder')
                    .update(count_used=F('count_used') + 1)
                )

                if updated == 0:
                    raise ValueError("CountConfiguration not found for kritoCoder")
                # logger.info(f"Incremented XML count for company {company.name}: {company.used_xml_count}/{company.xml_count}")           
            
            print(f"✅ Codebook {codebook_upload.codebook_id} generated successfully")

        except Exception as e:
            print(f"❌ Error generating codebook: {str(e)}")
            try:
                codebook_upload = CodebookUpload.objects.get(id=upload_id)
                codebook_upload.status = 'failed'
                codebook_upload.error_message = str(e)
                codebook_upload.save()
            except:
                pass


class CodebookDetailAPIView(APIView):
    """GET /api/code-map/codebook/{codebook_id}/ - Get codebook by codebook_id"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def get(self, request, codebook_id):
        codebook = get_object_or_404(CodebookUpload, codebook_id=codebook_id)

        return Response({
            'id': str(codebook.id),
            'codebook_id': codebook.codebook_id,
            'original_filename': codebook.original_filename,
            'response_column': codebook.response_column,
            'status': codebook.status,
            'error_message': codebook.error_message,
            'codebook_json': codebook.codebook_json,
            'created_at': codebook.created_at,
            'updated_at': codebook.updated_at
        })


class CodebookStatusAPIView(APIView):
    """GET /api/code-map/status/{id}/ - Get status by upload ID"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def get(self, request, upload_id):
        codebook = get_object_or_404(CodebookUpload, id=upload_id)
        serializer = CodebookUploadSerializer(codebook)
        return Response(serializer.data)


class CodebookListAPIView(APIView):
    """GET /api/code-map/list/ - List all codebooks for current user"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def get(self, request):
        codebooks = CodebookUpload.objects.filter(created_by=request.user)
        serializer = CodebookUploadSerializer(codebooks, many=True)
        return Response(serializer.data)


# =========================================================
# STAGE 2: MAPPING APIs
# =========================================================

class MappingGenerateAPIView(APIView):
    """POST /api/code-map/map/ - Map responses to codebook (Stage 2)"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def post(self, request):
        serializer = MappingGenerateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        codebook_id = serializer.validated_data['codebook_id']

        # Get the codebook
        codebook = get_object_or_404(CodebookUpload, codebook_id=codebook_id)

        # Check if codebook is completed
        if codebook.status != 'completed':
            return Response({
                'error': f'Codebook is not ready. Current status: {codebook.status}'
            }, status=status.HTTP_400_BAD_REQUEST)

        # Check if codebook has data
        if not codebook.codebook_json:
            return Response({
                'error': 'Codebook has no categories generated'
            }, status=status.HTTP_400_BAD_REQUEST)

        # Get or create MappedResponses record (replace existing if exists)
        mapped_response, created = MappedResponses.objects.get_or_create(
            codebook=codebook,
            defaults={
                'created_by': request.user,
                'status': 'pending'
            }
        )

        # If existing, reset it for re-processing
        if not created:
            mapped_response.status = 'pending'
            mapped_response.error_message = None
            mapped_response.mapped_json = None
            mapped_response.save()

        # Start background processing
        thread = threading.Thread(
            target=self._process_mapping,
            args=(mapped_response.id,)
        )
        thread.start()

        return Response({
            'id': str(mapped_response.id),
            'codebook_id': codebook_id,
            'status': 'pending',
            'message': 'Response mapping started'
        }, status=status.HTTP_201_CREATED)

    def _process_mapping(self, mapping_id):
        """Background task to map responses"""
        try:
            mapped_response = MappedResponses.objects.get(id=mapping_id)
            mapped_response.status = 'processing'
            mapped_response.save()

            codebook = mapped_response.codebook

            # Map responses to codebook
            mapped_output = map_responses_to_codebook(
                file_path=codebook.uploaded_file.path,
                response_column=codebook.response_column,
                codebook_json=codebook.codebook_json,
                question_id=codebook.codebook_id
            )

            # Save to database
            mapped_response.mapped_json = mapped_output
            mapped_response.status = 'completed'
            mapped_response.save()

            print(f"✅ Mapping for {codebook.codebook_id} completed successfully")

        except Exception as e:
            print(f"❌ Error mapping responses: {str(e)}")
            import traceback
            traceback.print_exc()
            try:
                mapped_response = MappedResponses.objects.get(id=mapping_id)
                mapped_response.status = 'failed'
                mapped_response.error_message = str(e)
                mapped_response.save()
            except:
                pass


class MappingDetailAPIView(APIView):
    """GET /api/code-map/mapping/{codebook_id}/ - Get mapped responses by codebook_id"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def get(self, request, codebook_id):
        codebook = get_object_or_404(CodebookUpload, codebook_id=codebook_id)
        mapped_response = MappedResponses.objects.filter(codebook=codebook).first()

        if not mapped_response:
            return Response({
                'error': 'No mapping found for this codebook'
            }, status=status.HTTP_404_NOT_FOUND)

        return Response({
            'id': str(mapped_response.id),
            'codebook_id': codebook_id,
            'status': mapped_response.status,
            'error_message': mapped_response.error_message,
            'mapped_json': mapped_response.mapped_json,
            'created_at': mapped_response.created_at,
            'updated_at': mapped_response.updated_at
        })


class MappingStatusAPIView(APIView):
    """GET /api/code-map/mapping-status/{id}/ - Get mapping status by ID"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def get(self, request, mapping_id):
        mapped_response = get_object_or_404(MappedResponses, id=mapping_id)
        serializer = MappedResponsesSerializer(mapped_response)
        return Response(serializer.data)


# =========================================================
# UPDATE APIs
# =========================================================

class CodebookUpdateAPIView(APIView):
    """PATCH /api/code-map/codebook/{codebook_id}/ - Update codebook"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def patch(self, request, codebook_id):
        codebook = get_object_or_404(CodebookUpload, codebook_id=codebook_id)

        serializer = CodebookUpdateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        # Update fields if provided
        if 'codebook_json' in serializer.validated_data:
            codebook.codebook_json = serializer.validated_data['codebook_json']

        if 'status' in serializer.validated_data:
            codebook.status = serializer.validated_data['status']

        codebook.save()

        return Response({
            'id': str(codebook.id),
            'codebook_id': codebook.codebook_id,
            'status': codebook.status,
            'message': 'Codebook updated successfully'
        })


class CodebookCategoryUpdateAPIView(APIView):
    """PATCH /api/code-map/codebook/{codebook_id}/category/ - Update single category"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def patch(self, request, codebook_id):
        codebook = get_object_or_404(CodebookUpload, codebook_id=codebook_id)

        serializer = CodebookCategoryUpdateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        category_id = serializer.validated_data['id']

        # Find and update the category
        updated = False
        for cat in codebook.codebook_json:
            if cat.get('id') == category_id:
                if 'category' in serializer.validated_data:
                    cat['category'] = serializer.validated_data['category']
                if 'description' in serializer.validated_data:
                    cat['description'] = serializer.validated_data['description']
                if 'numericCode' in serializer.validated_data:
                    cat['numericCode'] = serializer.validated_data['numericCode']
                if 'active' in serializer.validated_data:
                    cat['active'] = serializer.validated_data['active']
                updated = True
                break

        if not updated:
            return Response({
                'error': f'Category with id {category_id} not found'
            }, status=status.HTTP_404_NOT_FOUND)

        codebook.save()

        return Response({
            'codebook_id': codebook.codebook_id,
            'category_id': category_id,
            'message': 'Category updated successfully'
        })


class MappingUpdateAPIView(APIView):
    """PATCH /api/code-map/mapping/{codebook_id}/ - Update mapped responses"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def patch(self, request, codebook_id):
        codebook = get_object_or_404(CodebookUpload, codebook_id=codebook_id)
        mapped_response = MappedResponses.objects.filter(codebook=codebook).first()

        if not mapped_response:
            return Response({
                'error': 'No mapping found for this codebook'
            }, status=status.HTTP_404_NOT_FOUND)

        serializer = MappedResponseUpdateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        if 'mapped_json' in serializer.validated_data:
            mapped_response.mapped_json = serializer.validated_data['mapped_json']

        if 'status' in serializer.validated_data:
            mapped_response.status = serializer.validated_data['status']

        mapped_response.save()

        return Response({
            'id': str(mapped_response.id),
            'codebook_id': codebook_id,
            'status': mapped_response.status,
            'message': 'Mapping updated successfully'
        })


class SingleMappedResponseUpdateAPIView(APIView):
    """PATCH /api/code-map/mapping/{codebook_id}/response/ - Update single response"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def patch(self, request, codebook_id):
        codebook = get_object_or_404(CodebookUpload, codebook_id=codebook_id)
        mapped_response = MappedResponses.objects.filter(codebook=codebook).first()

        if not mapped_response:
            return Response({
                'error': 'No mapping found for this codebook'
            }, status=status.HTTP_404_NOT_FOUND)

        serializer = SingleMappedResponseUpdateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        response_id = serializer.validated_data['responseId']

        # Find and update the response
        updated = False
        for resp in mapped_response.mapped_json:
            if resp.get('responseId') == response_id:
                if 'codes' in serializer.validated_data:
                    resp['codes'] = serializer.validated_data['codes']
                if 'confidence' in serializer.validated_data:
                    resp['confidence'] = serializer.validated_data['confidence']
                if 'reason' in serializer.validated_data:
                    resp['reason'] = serializer.validated_data['reason']
                updated = True
                break

        if not updated:
            return Response({
                'error': f'Response with id {response_id} not found'
            }, status=status.HTTP_404_NOT_FOUND)

        mapped_response.save()

        return Response({
            'codebook_id': codebook_id,
            'responseId': response_id,
            'message': 'Response updated successfully'
        })


# =========================================================
# FILTER APIs
# =========================================================

class CodebookFilterAPIView(APIView):
    """GET /api/code-map/codebooks/filter/ - Filter codebooks"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def get(self, request):
        queryset = CodebookUpload.objects.filter(created_by=request.user)

        # Filter by status
        status_filter = request.query_params.get('status')
        if status_filter:
            queryset = queryset.filter(status=status_filter)

        # Filter by codebook_id (partial match)
        codebook_id = request.query_params.get('codebook_id')
        if codebook_id:
            queryset = queryset.filter(codebook_id__icontains=codebook_id)

        # Filter by filename (partial match)
        filename = request.query_params.get('filename')
        if filename:
            queryset = queryset.filter(original_filename__icontains=filename)

        # Filter by response_column
        response_column = request.query_params.get('response_column')
        if response_column:
            queryset = queryset.filter(response_column__icontains=response_column)

        # Filter by date range
        created_after = request.query_params.get('created_after')
        if created_after:
            queryset = queryset.filter(created_at__gte=created_after)

        created_before = request.query_params.get('created_before')
        if created_before:
            queryset = queryset.filter(created_at__lte=created_before)

        # Ordering
        order_by = request.query_params.get('order_by', '-created_at')
        queryset = queryset.order_by(order_by)

        # Pagination
        page = int(request.query_params.get('page', 1))
        page_size = int(request.query_params.get('page_size', 20))
        start = (page - 1) * page_size
        end = start + page_size

        total_count = queryset.count()
        codebooks = queryset[start:end]

        serializer = CodebookUploadSerializer(codebooks, many=True)

        return Response({
            'total': total_count,
            'page': page,
            'page_size': page_size,
            'results': serializer.data
        })


class MappingFilterAPIView(APIView):
    """GET /api/code-map/mappings/filter/ - Filter mappings"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def get(self, request):
        queryset = MappedResponses.objects.filter(created_by=request.user)

        # Filter by status
        status_filter = request.query_params.get('status')
        if status_filter:
            queryset = queryset.filter(status=status_filter)

        # Filter by codebook_id
        codebook_id = request.query_params.get('codebook_id')
        if codebook_id:
            queryset = queryset.filter(codebook__codebook_id__icontains=codebook_id)

        # Filter by date range
        created_after = request.query_params.get('created_after')
        if created_after:
            queryset = queryset.filter(created_at__gte=created_after)

        created_before = request.query_params.get('created_before')
        if created_before:
            queryset = queryset.filter(created_at__lte=created_before)

        # Ordering
        order_by = request.query_params.get('order_by', '-created_at')
        queryset = queryset.order_by(order_by)

        # Pagination
        page = int(request.query_params.get('page', 1))
        page_size = int(request.query_params.get('page_size', 20))
        start = (page - 1) * page_size
        end = start + page_size

        total_count = queryset.count()
        mappings = queryset[start:end]

        serializer = MappedResponsesSerializer(mappings, many=True)

        return Response({
            'total': total_count,
            'page': page,
            'page_size': page_size,
            'results': serializer.data
        })


class CodebookCategoryFilterAPIView(APIView):
    """GET /api/code-map/codebook/{codebook_id}/categories/filter/ - Filter categories within a codebook"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def get(self, request, codebook_id):
        codebook = get_object_or_404(CodebookUpload, codebook_id=codebook_id)

        categories = codebook.codebook_json or []

        # Filter by category name (partial match)
        category_name = request.query_params.get('category')
        if category_name:
            categories = [c for c in categories if category_name.lower() in c.get('category', '').lower()]

        # Filter by parentCategory
        parent = request.query_params.get('parentCategory')
        if parent:
            if parent.lower() == 'null':
                categories = [c for c in categories if c.get('parentCategory') is None]
            else:
                categories = [c for c in categories if parent.lower() in (c.get('parentCategory') or '').lower()]

        # Filter by isNetCategory
        is_net = request.query_params.get('isNetCategory')
        if is_net:
            is_net_bool = is_net.lower() == 'true'
            categories = [c for c in categories if c.get('isNetCategory') == is_net_bool]

        # Filter by active status
        active = request.query_params.get('active')
        if active:
            categories = [c for c in categories if c.get('active') == active]

        # Filter by numericCode range
        code_min = request.query_params.get('code_min')
        if code_min:
            categories = [c for c in categories if c.get('numericCode') is not None and c.get('numericCode') >= int(code_min)]

        code_max = request.query_params.get('code_max')
        if code_max:
            categories = [c for c in categories if c.get('numericCode') is not None and c.get('numericCode') <= int(code_max)]

        return Response({
            'codebook_id': codebook_id,
            'total': len(categories),
            'categories': categories
        })


class MappedResponseFilterAPIView(APIView):
    """GET /api/code-map/mapping/{codebook_id}/responses/filter/ - Filter responses within a mapping"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def get(self, request, codebook_id):
        codebook = get_object_or_404(CodebookUpload, codebook_id=codebook_id)
        mapped_response = MappedResponses.objects.filter(codebook=codebook).first()

        if not mapped_response:
            return Response({
                'error': 'No mapping found for this codebook'
            }, status=status.HTTP_404_NOT_FOUND)

        responses = mapped_response.mapped_json or []

        # Filter by responseText (partial match)
        text = request.query_params.get('text')
        if text:
            responses = [r for r in responses if text.lower() in r.get('responseText', '').lower()]

        # Filter by code (has specific code)
        code = request.query_params.get('code')
        if code:
            code_int = int(code)
            responses = [r for r in responses if code_int in [v for v in r.get('codes', {}).values() if v is not None]]

        # Filter by confidence range
        confidence_min = request.query_params.get('confidence_min')
        if confidence_min:
            responses = [r for r in responses if r.get('confidence', 0) >= float(confidence_min)]

        confidence_max = request.query_params.get('confidence_max')
        if confidence_max:
            responses = [r for r in responses if r.get('confidence', 1) <= float(confidence_max)]

        # Pagination
        page = int(request.query_params.get('page', 1))
        page_size = int(request.query_params.get('page_size', 50))
        start = (page - 1) * page_size
        end = start + page_size

        total_count = len(responses)
        paginated_responses = responses[start:end]

        return Response({
            'codebook_id': codebook_id,
            'total': total_count,
            'page': page,
            'page_size': page_size,
            'responses': paginated_responses
        })


# =========================================================
# STAGE 3: REPORT APIs
# =========================================================

class ReportGenerateAPIView(APIView):
    """POST /api/code-map/report/ - Generate or regenerate report for a codebook"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def post(self, request):
        codebook_id = request.data.get('codebook_id')
        if not codebook_id:
            return Response({
                'error': 'codebook_id is required'
            }, status=status.HTTP_400_BAD_REQUEST)

        codebook = get_object_or_404(CodebookUpload, codebook_id=codebook_id)
        mapped = MappedResponses.objects.filter(codebook=codebook).first()

        if not mapped or mapped.status != 'completed':
            return Response({
                'error': 'Mapping not ready. Complete mapping first.'
            }, status=status.HTTP_400_BAD_REQUEST)

        if not codebook.codebook_json or not mapped.mapped_json:
            return Response({
                'error': 'No codebook or mapping data available'
            }, status=status.HTTP_400_BAD_REQUEST)

        # Get or create report
        report, created = CodeMapReport.objects.get_or_create(
            codebook=codebook,
            defaults={'created_by': request.user, 'status': 'pending'}
        )

        # Start background processing
        thread = threading.Thread(
            target=self._process_report,
            args=(report.id,)
        )
        thread.start()

        return Response({
            'id': str(report.id),
            'codebook_id': codebook_id,
            'status': 'pending',
            'message': 'Report generation started'
        }, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    def _process_report(self, report_id):
        """Background task to generate report"""
        try:
            report = CodeMapReport.objects.get(id=report_id)
            report.status = 'processing'
            report.save()

            codebook = report.codebook
            mapped = MappedResponses.objects.get(codebook=codebook)

            # Generate report
            report_data = generate_report(
                codebook_json=codebook.codebook_json,
                mapped_json=mapped.mapped_json,
                codebook_id=codebook.codebook_id
            )

            # Update report model
            summary = report_data["summary"]
            report.total_responses = summary["total_responses"]
            report.total_categories = summary["total_categories"]
            report.total_net_categories = summary["total_net_categories"]
            report.total_sub_categories = summary["total_sub_categories"]
            report.avg_codes_per_response = summary["avg_codes_per_response"]
            report.avg_confidence = summary["avg_confidence"]

            report.category_usage = report_data["category_usage"]
            report.code_position_report = report_data["code_position_report"]
            report.control_summary = report_data["control_summary"]
            report.parent_category_summary = report_data["parent_category_summary"]
            report.confidence_distribution = report_data["confidence_distribution"]
            report.sentiment_summary = report_data["sentiment_summary"]
            report.top_categories = report_data["top_categories"]
            report.response_length_stats = report_data["response_length_stats"]
            report.chart_data = report_data["chart_data"]

            report.codebook_version_hash = report_data["codebook_version_hash"]
            report.mapping_version_hash = report_data["mapping_version_hash"]
            report.report_version += 1
            report.status = 'completed'
            report.error_message = None
            report.save()

            print(f"✅ Report generated for {codebook.codebook_id}")

        except Exception as e:
            print(f"❌ Error generating report: {str(e)}")
            import traceback
            traceback.print_exc()
            try:
                report = CodeMapReport.objects.get(id=report_id)
                report.status = 'failed'
                report.error_message = str(e)
                report.save()
            except:
                pass


class ReportDetailAPIView(APIView):
    """GET /api/code-map/report/{codebook_id}/ - Get full report"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def get(self, request, codebook_id):
        codebook = get_object_or_404(CodebookUpload, codebook_id=codebook_id)
        report = CodeMapReport.objects.filter(codebook=codebook).first()

        if not report:
            return Response({
                'error': 'No report found for this codebook. Generate one first.'
            }, status=status.HTTP_404_NOT_FOUND)

        serializer = CodeMapReportSerializer(report)
        return Response(serializer.data)


class ReportSummaryAPIView(APIView):
    """GET /api/code-map/report/{codebook_id}/summary/ - Get report summary only"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def get(self, request, codebook_id):
        codebook = get_object_or_404(CodebookUpload, codebook_id=codebook_id)
        report = CodeMapReport.objects.filter(codebook=codebook).first()

        if not report:
            return Response({
                'error': 'No report found for this codebook'
            }, status=status.HTTP_404_NOT_FOUND)

        serializer = CodeMapReportSummarySerializer(report)
        return Response(serializer.data)


class ReportChartDataAPIView(APIView):
    """GET /api/code-map/report/{codebook_id}/charts/ - Get chart-ready data"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def get(self, request, codebook_id):
        codebook = get_object_or_404(CodebookUpload, codebook_id=codebook_id)
        report = CodeMapReport.objects.filter(codebook=codebook).first()

        if not report:
            return Response({
                'error': 'No report found for this codebook'
            }, status=status.HTTP_404_NOT_FOUND)

        chart_type = request.query_params.get('type', 'all')

        if chart_type == 'all':
            return Response({
                'codebook_id': codebook_id,
                'chart_data': report.chart_data
            })

        chart_mapping = {
            'pie': 'pieChart',
            'bar': 'barChart',
            'horizontal_bar': 'horizontalBar',
            'confidence': 'confidenceChart',
            'sentiment': 'sentimentDonut'
        }

        chart_key = chart_mapping.get(chart_type)
        if not chart_key:
            return Response({
                'error': f'Invalid chart type. Options: {list(chart_mapping.keys())}'
            }, status=status.HTTP_400_BAD_REQUEST)

        return Response({
            'codebook_id': codebook_id,
            'chart_type': chart_type,
            'data': report.chart_data.get(chart_key, {})
        })


class ReportCategoryUsageAPIView(APIView):
    """GET /api/code-map/report/{codebook_id}/category-usage/ - Get category usage data"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def get(self, request, codebook_id):
        codebook = get_object_or_404(CodebookUpload, codebook_id=codebook_id)
        report = CodeMapReport.objects.filter(codebook=codebook).first()

        if not report:
            return Response({
                'error': 'No report found for this codebook'
            }, status=status.HTTP_404_NOT_FOUND)

        # Optional filters
        parent = request.query_params.get('parent')
        min_count = request.query_params.get('min_count')
        sort_by = request.query_params.get('sort_by', 'count')  # count or percent

        data = report.category_usage

        if parent:
            if parent.lower() == 'null':
                data = [c for c in data if c.get('parentCategory') is None]
            else:
                data = [c for c in data if parent.lower() in (c.get('parentCategory') or '').lower()]

        if min_count:
            data = [c for c in data if c.get('count', 0) >= int(min_count)]

        if sort_by == 'percent':
            data = sorted(data, key=lambda x: x.get('percent', 0), reverse=True)

        return Response({
            'codebook_id': codebook_id,
            'total': len(data),
            'category_usage': data
        })


class ReportParentCategoryAPIView(APIView):
    """GET /api/code-map/report/{codebook_id}/parent-categories/ - Get parent category aggregation"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def get(self, request, codebook_id):
        codebook = get_object_or_404(CodebookUpload, codebook_id=codebook_id)
        report = CodeMapReport.objects.filter(codebook=codebook).first()

        if not report:
            return Response({
                'error': 'No report found for this codebook'
            }, status=status.HTTP_404_NOT_FOUND)

        return Response({
            'codebook_id': codebook_id,
            'total_parents': len(report.parent_category_summary),
            'parent_categories': report.parent_category_summary
        })


class ReportStatusAPIView(APIView):
    """GET /api/code-map/report-status/{id}/ - Get report status by ID"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def get(self, request, report_id):
        report = get_object_or_404(CodeMapReport, id=report_id)
        return Response({
            'id': str(report.id),
            'codebook_id': report.codebook.codebook_id,
            'status': report.status,
            'error_message': report.error_message,
            'report_version': report.report_version,
            'updated_at': report.updated_at
        })


class ReportListAPIView(APIView):
    """GET /api/code-map/reports/ - List all reports for current user"""
    permission_classes = [IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def get(self, request):
        reports = CodeMapReport.objects.filter(created_by=request.user)

        # Filter by status
        status_filter = request.query_params.get('status')
        if status_filter:
            reports = reports.filter(status=status_filter)

        serializer = CodeMapReportSummarySerializer(reports, many=True)
        return Response({
            'total': reports.count(),
            'reports': serializer.data
        })
