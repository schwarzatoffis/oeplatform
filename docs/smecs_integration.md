# SMECS Integration

## Overview

SMECS (Software Metadata Extraction and Curation Software) is integrated into the
oeplatform as an external metadata editor for the NFDI4Energy Software Registry.
Users can click "Edit Metadata" on any software entry to open it in SMECS's
curation UI, make changes, and publish them back to the registry.

## Architecture

- SMECS runs as a standalone service inside the OEP Docker network (`smecs:8000`)
- OEP and SMECS communicate via HTTP:
  - **OEP → SMECS**: Redirect with `registry_id` query parameter only
  - **SMECS → OEP**: REST API calls to `/nfdi-registry/v1/software/<id>/`

```
┌────────────────────────────────────────────────────────────────────┐
│  OEP Docker Network (same network)                                 │
│                                                                    │
│  ┌─────────────┐  ┌───────────┐  ┌─────────────────────┐          │
│  │ OEP web     │  │  Fuseki   │  │ SMECS (internal)    │          │
│  │ :8000       │  │  :3030    │  │ :8000               │          │
│  └──────┬──────┘  └─────┬─────┘  └──────────┬──────────┘          │
│         │               │                    │                     │
│         │  /nfdi-registry/smecs-edit/<id>/  │                     │
│         │ ────────────────────────────────► │                     │
│         │               SPARQL GET          │                     │
│         │ ◄──────────────────────────────── │                     │
│         │                                    │                     │
│         │  Browser → SMECS_EXTERNAL_URL      │                     │
│         │  (/meta_creator/from-registry/?registry_id=...)  │  load + edit       │
│         │                                    │                     │
│         │  OEP_API_BASE/nfdi-registry/v1/software/<id>/│                     │
│         │ ◄──────────────────────────────────│  publish (server)   │
│         │               SPARQL INSERT/DELETE │                     │
│         │                                    │                     │
└─────────┴────────────────────────────────────┴─────────────────────┘
```

## Endpoints

### OEP Side

| URL | Method | Purpose |
|-----|--------|---------|
| `/nfdi-registry/smecs-edit/<software_id>/` | GET | Redirects to SMECS with registry metadata loaded |
| `/nfdi-registry/v1/software/<software_id>/` | GET | Returns current metadata as JSON (for SMECS to load) |
| `/nfdi-registry/v1/software/<software_id>/` | POST | Accepts JSON-LD metadata, writes to Fuseki via SPARQL |

### SMECS Side

| URL | Method | Purpose |
|-----|--------|---------|
| `/from-registry/?registry_id=` | GET | Loads registry metadata into curation UI |
| `/from-registry/?registry_id=&do_validation=1` | GET | Same as above, with validation enabled on load |
| `/meta_creator/api/validate-jsonld/` | POST | Validates JSON-LD metadata before publishing |
| (standard SMECS endpoints) | | Extract from repo, import from file, download JSON |

## Data Flow

1. User visits `/nfdi-registry/software/<id>/` and clicks **Edit Metadata**
2. OEP `smecs_edit_view` fetches the current metadata from Fuseki via SPARQL
3. OEP redirects to `http://localhost:8001/meta_creator/from-registry/?registry_id=<id>` (SMECS_EXTERNAL_URL)
4. SMECS `from_registry` view calls `GET <oep_api>/nfdi-registry/v1/software/<id>/`
   - **Validation on load:** By default, no schema validation is performed on load.
     To enable strict validation, append `?do_validation=1` to the SMECS URL.
     This validates all required fields and will block the form from loading if
     the metadata is invalid.
5. OEP `SoftwareMetadataAPIView` returns the metadata as JSON
6. SMECS calls `init_curated_metadata(metadata)` — creates a fresh curation structure
7. User edits metadata in the SMECS curation UI
8. User clicks **Publish to Registry** (only shown for registry-loaded entries)
   - SMECS **always** validates first via `POST /meta_creator/api/validate-jsonld/`
   - If validation fails → validation error is shown, form stays open
   - If validation passes → `POST` to `OEP_API/nfdi-registry/v1/software/<id>/`
9. OEP `SoftwareMetadataAPIView` `POST`s the JSON-LD to `OEP_API/nfdi-registry/v1/software/<id>/`
10. OEP `SoftwareMetadataAPIView` validates and calls `write_software_metadata()`
11. SPARQL UPDATE: DELETE all triples about this subject, then INSERT new data
12. Success/error shown in SMECS UI

## Configuration

### Environment Variables

Set in `docker-compose.dev.yaml` under the `web` service:

| Variable | Default | Purpose |
|----------|---------|---------|
| `SMECS_URL` | `http://smecs:8000` | Internal Docker network URL of SMECS (for server-to-server calls) |
| `SMECS_EXTERNAL_URL` | `http://localhost:8001` | Host-accessible URL of SMECS (for browser redirects) |
| `OEP_API_BASE` | `http://web:8000` | Base URL of the OEP web service (used by SMECS for API calls) |

Also available via `EXTERNAL_URLS` in `oeplatform/settings.py`:
```python
EXTERNAL_URLS = {
    "smecs_url": "http://smecs:8000",
    "oep_api_base": "http://web:8000",
}
```

### Import Form (JSON-LD File Upload)

The SMECS index page (`/`) includes an **Import** section for loading JSON-LD files:

- **File upload only** — no paste, no URL fetch
- **Max file size:** 1 MB
- **Semantics:** Replace — importing a file overwrites any existing curation data in memory
- **Validation:** Validates JSON-LD structure and checks required ERSMeta fields on import
- **Supported contexts:** CodeMeta and ERSMeta (`@context` identifies which)

### Docker

SMECS is added to `docker/docker-compose.dev.yaml` only (not production compose):

```yaml
services:
  smecs:
    build:
      context: ../smecs
      dockerfile: Dockerfile
    container_name: smecs
    ports:
      - "8001:8000"
    environment:
      SOFTWARE_REGISTRY_HOST: fuseki
      SOFTWARE_REGISTRY_PORT: "3030"
      SOFTWARE_REGISTRY_DATASET: "software_registry"
      FUSEKI_USER: "admin"
      FUSEKI_PASSWORD: "changeme"
      OEP_API_BASE: "http://web:8000/nfdi-registry/v1"
      OEP_EXTERNAL_URL: "http://localhost:8000"
      SMECS_EXTERNAL_URL: "http://localhost:8001"
    depends_on:
      - fuseki
```

The OEP `web` service also needs these env vars for the SMECS integration:
```yaml
environment:
  FUSEKI_USER: "admin"
  FUSEKI_PASSWORD: "changeme"
  SMECS_URL: "http://smecs:8000"
  SMECS_EXTERNAL_URL: "http://localhost:8001"
  OEP_API_BASE: "http://web:8000/nfdi-registry/v1"
```

## Software ID Encoding

Software IDs in URLs are URL-encoded (via `urllib.parse.quote()` in Python).
URL patterns use `(?P<software_id>.+)` to capture the full encoded string including
any slashes. The ID is decoded via `urllib.parse.unquote()` before use in SPARQL
queries, and SPARQL literal values are escaped via `escape_sparql_literal()`.

Example:
- URL: `/nfdi-registry/software/http%3A%2F%2Fexample.org%2Fsoftware%2Fbalmorel/`
- Decoded ID: `http://example.org/software/balmorel`

## Files Changed

### OEP (oeplatform repo)

| File | Change |
|------|--------|
| `docker/docker-compose.dev.yaml` | Added `smecs` service; added `SMECS_URL`, `SMECS_EXTERNAL_URL`, `OEP_API_BASE`, `OEP_EXTERNAL_URL`, `FUSEKI_USER`, `FUSEKI_PASSWORD` env vars |
| `nfdi_registry/sparql_software.py` | Fixed URL encoding in reads; added `write_software_metadata()`, `delete_software_metadata()`, `build_ersmeta_graph()`, `execute_sparql_update()`; added Fuseki HTTP Basic auth; fixed SPARQL Turtle abbreviated syntax |
| `nfdi_registry/views.py` | Added `smecs_edit_view()` |
| `nfdi_registry/urls.py` | Added `smecs-edit/(?P<software_id>.+)/` route; relaxed ID pattern from `[^/]+` to `.+` |
| `nfdi_registry/templates/nfdi_registry/software-detail.html` | Added "Edit Metadata" button |
| `api/views.py` | Added `SoftwareMetadataAPIView` (GET: read; POST: write); added `_transform_registry_metadata()` with contributor reconstruction and required_defaults |
| `nfdi_registry/urls.py` | Added `v1/software/<path:software_id>/` route |
| `oeplatform/settings.py` | Added `smecs_url` and `oep_api_base` to `EXTERNAL_URLS` |
| `oeplatform/securitysettings.py` | Added `ALLOWED_HOSTS` with `localhost`, `127.0.0.1`, `web` when `DEBUG=True` |

### SMECS (SMECS repo)

| File | Change |
|------|--------|
| `compose/start` | Changed gunicorn bind from port `80` to `8000` |
| `compose/Dockerfile` | Upgraded Python from `3.8.0-slim` to `3.11-slim`; added `git` before `pip install` |
| `requirements.txt` | Added `requests>=2.28.0` |
| `meta_creator/import_metadata.py` | New file: JSON-LD file parsing, size validation (1 MB max), replace semantics |
| `meta_creator/validate_jsonLD.py` | Updated: `validate_jsonld()` supports both CodeMeta and ERSMeta contexts |
| `meta_creator/urls.py` | Added `from-registry/` and `api/validate-jsonld/` routes |
| `meta_creator/views.py` | Added `from_registry()`, `validate_jsonld_api()` views |
| `meta_creator/templates/meta_creator/showdata.html` | Added "Publish to Registry" button and AJAX handler with validation-first flow |
| `meta_creator/templates/meta_creator/index.html` | Added import form section for JSON-LD file upload |
| `templates/base.html` | Removed undefined JS function calls; removed duplicate jQuery; removed non-existent Zurb Foundation plugin call |

## Known Limitations

The following limitations are tracked here for development reference. Each
should be addressed before production use.

### 1. Complex nested metadata fields cannot be written back to Fuseki

Several ERSMeta fields contain **nested objects** (dicts/lists) that are
stored as Python `repr()`-style strings in Fuseki. The `build_ersmeta_graph()`
function cannot serialize these back to proper RDF — they are skipped on
write.

**Skipped on write (read-only):**

| Field | ERSMeta type | Stored as |
|-------|-------------|-----------|
| `author` | `Person[]` | `"{'@type': 'Person', ...}"` string |
| `maintainer` | `Person[]` | `"{'@type': 'Person', ...}"` string |
| `contributor` | `Person[]` | Full Person entities in Fuseki (read works, write skips) |
| `referencePublication` | `CreativeWork[]` | `"[{'@type': 'ScholarlyArticle', ...}]"` string |
| `preferredCitation` | `CreativeWork` | `"{'@type': 'ScholarlyArticle', ...}"` string |
| `usedInPublication` | `CreativeWork[]` | `"[{'@type': 'ScholarlyArticle', ...}]"` string |
| `sdLicense` | `CreativeWork` | `{"@type": "CreativeWork", "identifier": "CC0-1.0"}` |
| `sdPublisher` | `Organization` | `"NFDI4Energy Software Registry"` string |

**Root cause:** `build_ersmeta_graph()` calls `str(value)` on each field,
producing Python dict/list repr strings that are valid RDF string literals
but not proper linked data. The proper fix is to expand these to full RDF
entity blocks using `schema:Person`, `schema:CreativeWork`, etc.

**Affected files:**
- `api/views.py` — `_transform_registry_metadata()` reconstructs these from
  SPARQL results but `SoftwareMetadataAPIView.post()` pops them before writing
- `nfdi_registry/sparql_software.py` — `build_ersmeta_graph()` skips them

### 2. Contributor reconstruction from SPARQL is fragile

The SPARQL query returns contributor data as 5 parallel `|||`-separated
strings (one per Person entity), one each for givenName, familyName, email,
identifier, and roleName. This approach is fragile because:

- It assumes all contributors have a `givenName` (if a Person entity in Fuseki
  lacks givenName, the alignment breaks)
- It does not handle URIs — only literal Person entities with givenName/familyName
- It cannot distinguish separate Person entities if they share the same givenName

**Root cause:** ERSMeta/Fuseki stores Person entities as `schema:givenName`,
`schema:familyName`, etc. literals, not as blank nodes with stable identifiers.
SPARQL GROUP_CONCAT with `|||` separator is a workaround.

**Affected files:**
- `nfdi_registry/sparql_software.py` — `get_software_by_id()` and `get_all_software()`
  SELECT clause and WHERE clause
- `api/views.py` — `_transform_registry_metadata()` reconstructs Person objects
  by aligning parallel arrays

### 3. Array fields written as separate RDF triples

**Status: Fixed** — array fields (`softwareType`, `developmentStatus`, `license`,
`keywords`, `programmingLanguage`, `applicationCategory`, `softwareRequirements`)
are now written as separate RDF triples with the same predicate, rather than as
Python `repr()` strings.

**How it works:** `build_ersmeta_graph()` detects `list` values and emits one
`predicate object` line per element. For `license: ['MIT', 'Apache-2.0']`:

```turtle
schema:license "MIT" ;
schema:license "Apache-2.0" .
```

On read, SPARQL `GROUP_CONCAT(..., separator=", ")` joins multiple values with
`", "` and `_transform_registry_metadata()` splits on `", "` to reconstruct the
array.

**Known state of existing entries:** Entries written before this fix contain
Python repr strings (e.g., `"['MIT']"`). They will no longer grow on re-publish
(the double-encoding is stable), but the dirty encoding persists. A one-time
migration (re-read and re-write through the API) would clean them — not done
automatically.

**Affected files:**
- `nfdi_registry/sparql_software.py` — `_format_array_field()`, `build_ersmeta_graph()`
- `api/views.py` — `_transform_registry_metadata()` splits on `", "`

### 4. SoftwareMetadataAPIView has no authentication

`SoftwareMetadataAPIView` currently uses `authentication_classes = []` and
`permission_classes = []` to allow unauthenticated requests. This is
appropriate for the internal Docker service architecture (SMECS calls OEP
without credentials), but is not secure for production use.

**Proper fix:** Add token-based authentication:
```python
authentication_classes = [TokenAuthentication]
permission_classes = [IsAuthenticated]
```
And pass an `Authorization: Token <token>` header from SMECS when calling
the OEP API.

**Affected files:**
- `api/views.py` — `SoftwareMetadataAPIView` class definition

### 5. Software ID URI construction is not URL-safe

`_build_software_uri()` concatenates the software_id directly into the RDF
URI without URL-encoding. If a software_id contains characters like `/`,
`#`, `?`, or space, the resulting URI is malformed.

**Proper fix:** Use `urllib.parse.quote(software_id, safe="")` when building
the URI, and update `get_software_by_id()` FILTER to also URL-decode or use
the encoded form consistently.

**Note:** This is mitigated because most software IDs in the registry are
simple slugs (e.g., `balmorel`, `antares_simulator`). IDs containing special
characters have not been observed in testing.

**Affected files:**
- `nfdi_registry/sparql_software.py` — `_build_software_uri()`,
  `get_software_by_id()` FILTER clause

### 6. SPARQL update requires Fuseki admin credentials

`execute_sparql_update()` and `execute_sparql_query()` send HTTP Basic Auth
credentials (`admin`/`admin`) to Fuseki. These are read from environment
variables `FUSEKI_USER` and `FUSEKI_PASSWORD`.

**Production concern:** Credentials are stored in plain text in
`docker-compose.dev.yaml`. For production, use Docker secrets or a
Fuseki configuration file with proper credential management.

**Affected files:**
- `nfdi_registry/sparql_software.py` — `execute_sparql_update()`,
  `execute_sparql_query()`
- `docker/docker-compose.dev.yaml` — `FUSEKI_USER`, `FUSEKI_PASSWORD` env vars

## Testing

After starting the dev environment (`docker compose -f docker-compose.dev.yaml up`):
1. Visit `http://localhost:8000/nfdi-registry/software/` — software list
2. Click any entry → detail page
3. Click **Edit Metadata** → should open SMECS with that entry's metadata loaded
4. Make a small change, click **Publish to Registry**
5. Verify the updated metadata persists on the OEP detail page