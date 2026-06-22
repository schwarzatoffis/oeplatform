import logging
import json
import os
from django.shortcuts import render
from django.urls import reverse
from django.http import (
    Http404,
    HttpRequest,
    HttpResponse,
    HttpResponseBadRequest,
    HttpResponseRedirect,
    JsonResponse,
)
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.generic import View
from oeplatform.settings import (
    EXTERNAL_URLS,
)
from api.helper import api_exception, JsonLikeResponse
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from dataedit.helper import (
    get_cancle_state,
)
from nfdi_registry.sparql_software import get_all_software

logger = logging.getLogger("nfdi-registry")

class RegistryJSONSchemaEditView(View):
    @method_decorator(never_cache)
    def get(self, request: HttpRequest) -> HttpResponse:
        context_dict = {
            "config": json.dumps(
                {
                    "cancle_url": get_cancle_state(self.request),
                    "standalone": True,
                    "create_url": reverse("oeo_ext:oeo-ext-plugin-ui-create"),
                }
            ),
            "oem_key_desc": EXTERNAL_URLS["oemetadata_key_description"],
            "oemetadata_tutorial": EXTERNAL_URLS["tutorials_oemetadata"],
            "oemetabuilder_tutorial": EXTERNAL_URLS["tutorials_oemetabuilder"],
        }
        return render(
            request,
            "nfdi_registry/meta_edit.html",
            context=context_dict,
        )

def nfdi_registry_view(request):
    """Render an empty placeholder page for the NFDI Registry temporary link."""
    return render(request, "nfdi_registry/nfdi-registry.html", {})

def nfdi_registry_shacl_view(request):
    """Render an empty placeholder page for the NFDI Registry temporary link."""
    return render(request, "nfdi_registry/nfdi-registry-shacl.html", {})


def software_list_view(request):
    """Render the NFDI4Energy Software Registry table page."""
    try:
        software_list = get_all_software(limit=1000)
        context = {
            "software_json": json.dumps(software_list),
        }
        return render(request, "nfdi_registry/software.html", context)
    except Exception as e:
        logger.error(f"Failed to load software list: {e}")
        context = {
            "software_json": json.dumps([]),
        }
        return render(request, "nfdi_registry/software.html", context)


def software_detail_view(request, software_id):
    """Render a detail page for a specific software entry."""
    from nfdi_registry.sparql_software import get_software_by_id
    try:
        software = get_software_by_id(software_id)
        if software is None:
            raise Http404("Software not found")
        context = {
            "software": software,
        }
        return render(request, "nfdi_registry/software-detail.html", context)
    except Exception as e:
        logger.error(f"Failed to load software detail for {software_id}: {e}")
        raise Http404("Software not found")


def smecs_edit_view(request, software_id):
    """
    Redirect to SMECS with the software registry metadata pre-loaded.

    Fetches the existing metadata from Fuseki and redirects to SMECS,
    which then loads it into the curation UI via the /from-registry/ endpoint.
    """
    from nfdi_registry.sparql_software import get_software_by_id
    from urllib.parse import urlencode, quote

    try:
        software = get_software_by_id(software_id)
        if software is None:
            raise Http404("Software not found")

        smecs_external_url = os.environ.get(
            "SMECS_EXTERNAL_URL", EXTERNAL_URLS.get("smecs_external_url", "http://localhost:8001")
        )
        oep_api_base = os.environ.get(
            "OEP_API_BASE", EXTERNAL_URLS.get("oep_api_base", "http://web:8000")
        )

        encoded_id = quote(software_id, safe="")
        redirect_url = (
            f"{smecs_external_url}/meta_creator/from-registry/"
            f"?registry_id={encoded_id}"
            #f"&oep_api={oep_api_base}"
        )
        return HttpResponseRedirect(redirect_url)

    except Exception as e:
        logger.error(f"Failed to prepare SMECS edit for {software_id}: {e}")
        raise Http404("Software not found")


def _transform_registry_metadata(spark: dict) -> dict:
    """
    Transform a SPARQL result dict into ERSMeta-compatible JSON-LD metadata.

    SPARQL uses shortened alias names (e.g. 'softwareName', 'types') that differ
    from ERSMeta field names (e.g. 'name', 'softwareType'). Semicolon-separated
    GROUP_CONCAT results need to become JSON arrays.

    Contributor handling: SPARQL returns contributor data as 5 parallel
    '|||'-separated strings (one per Person entity), one each for givenName,
    familyName, email, identifier, and roleName. Within each Person's fields,
    multiple values are separated by '; '. The API reconstructs nested Person
    objects by aligning values at the same index across all 5 parallel strings.

    ERSMeta required fields (set as defaults if missing):
      @context, name, softwareVersion, programmingLanguage, description,
      keywords, softwareType, developmentStatus, license, dateCreated,
      contributor, downloadUrl, metadataVersion, sdLicense, sdPublisher
    """
    key_map = {
        "softwareName": "name",
        "types": "softwareType",
        "languages": "programmingLanguage",
        "statuses": "developmentStatus",
        "categories": "applicationCategory",
        "licenses": "license",
        "documentationUrl": "documentation",
        "requirements": "softwareRequirements",
        "isAccessibleForFree": "isAccessibleForFree",
    }
    array_fields = {
        "programmingLanguage",
        "softwareType",
        "developmentStatus",
        "applicationCategory",
        "keywords",
        "license",
        "softwareRequirements",
    }
    required_defaults = {
        "@context": "https://github.com/NFDI4Energy/ERSmeta/blob/main/schema/ersmeta.jsonld",
        "@type": "EnergyResearchSoftware",
        "metadataVersion": "0.8",
        "sdPublisher": "NFDI4Energy Software Registry",
        "sdLicense": [{"@type": "CreativeWork", "identifier": "CC0-1.0"}],
        "softwareVersion": "unknown",
        "programmingLanguage": [],
        "description": "",
        "keywords": [],
        "softwareType": [],
        "developmentStatus": [],
        "license": [],
        "dateCreated": "1970-01-01T00:00:00Z",
        "contributor": [],
        "downloadUrl": "https://example.com/",
    }

    out = {}
    for k, v in spark.items():
        if v is None or v == "":
            continue
        key = key_map.get(k, k)
        if key in array_fields and isinstance(v, str):
            out[key] = [x.strip() for x in v.split(", ") if x.strip()]
        else:
            out[key] = v

    given_names = spark.get("contributorGivenNames", "") or ""
    family_names = spark.get("contributorFamilyNames", "") or ""
    emails = spark.get("contributorEmails", "") or ""
    identifiers = spark.get("contributorIdentifiers", "") or ""
    role_names = spark.get("contributorRoleNames", "") or ""

    given_list = [x.strip() for x in given_names.split("|||") if x.strip()]
    family_list = [x.strip() for x in family_names.split("|||") if x.strip()]
    email_list = [x.strip() for x in emails.split("|||") if x.strip()]
    id_list = [x.strip() for x in identifiers.split("|||") if x.strip()]
    role_list_raw = [x.strip() for x in role_names.split("|||") if x.strip()]

    num_persons = len(given_list)
    if num_persons == 0 and (family_names or emails or identifiers or role_names):
        num_persons = max(
            len(family_list), len(email_list), len(id_list), len(role_list_raw)
        )

    contributors = []
    for i in range(num_persons):
        roles_raw = role_list_raw[i] if i < len(role_list_raw) else ""
        roles = [r.strip() for r in roles_raw.split(";") if r.strip()] if roles_raw else []
        person = {
            "@type": "Person",
            "identifier": id_list[i] if i < len(id_list) else "",
            "givenName": given_list[i] if i < len(given_list) else "",
            "familyName": family_list[i] if i < len(family_list) else "",
            "roleName": roles,
            "email": [email_list[i]] if i < len(email_list) and email_list[i] else [],
        }
        contributors.append(person)

    if contributors:
        out["contributor"] = contributors

    for field, default_value in required_defaults.items():
        if field not in out or not out[field]:
            out[field] = default_value

    return out


class SoftwareMetadataAPIView(APIView):
    """API view for reading and writing software registry metadata.

    GET: Fetch current metadata for a software entry (for SMECS to load)
    POST: Write curated metadata back to the registry
    """

    authentication_classes = []
    permission_classes = []

    @api_exception
    def get(self, request: Request, software_id: str) -> JsonLikeResponse:
        from nfdi_registry.sparql_software import get_software_by_id

        software = get_software_by_id(software_id)
        if software is None:
            return Response(
                {"error": f"Software '{software_id}' not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        transformed = _transform_registry_metadata(software)
        return Response(transformed)

    @api_exception
    def post(self, request: Request, software_id: str) -> JsonLikeResponse:
        from nfdi_registry.sparql_software import write_software_metadata

        metadata = request.data
        if not isinstance(metadata, dict):
            return Response(
                {"error": "Request body must be a JSON object."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        required_fields = ["@context", "@type", "name"]
        missing = [f for f in required_fields if f not in metadata]
        if missing:
            return Response(
                {"error": f"Missing required fields: {', '.join(missing)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        for skip_field in (
            "contributor",
            "sdLicense",
            "sdPublisher",
            "metadataVersion",
            "@context",
            "@type",
            "author",
            "maintainer",
            "referencePublication",
            "preferredCitation",
            "usedInPublication",
        ):
            metadata.pop(skip_field, None)

        try:
            write_software_metadata(software_id, metadata)
            return Response(
                {"message": f"Software '{software_id}' updated successfully."},
                status=status.HTTP_201_CREATED,
            )
        except ValueError as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )