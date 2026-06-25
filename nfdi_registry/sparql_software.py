"""
SPARQL queries for the NFDI4Energy Software Registry.
Loads data from the oeplatform Fuseki server using ERSMeta schema.

SPDX-FileCopyrightText: 2025 NFDI4Energy
SPDX-License-Identifier: AGPL-3.0-or-later
"""

import logging
import os
from typing import Optional
from urllib.parse import unquote, quote

import requests

logger = logging.getLogger("nfdi-registry")

SOFTWARE_REGISTRY_SPARQL_HOST = os.environ.get("SOFTWARE_REGISTRY_HOST", "fuseki")
SOFTWARE_REGISTRY_SPARQL_PORT = os.environ.get("SOFTWARE_REGISTRY_PORT", "3030")
SOFTWARE_REGISTRY_DATASET = os.environ.get("SOFTWARE_REGISTRY_DATASET", "software_registry")
SOFTWARE_REGISTRY_SPARQL_ENDPOINT = f"http://{SOFTWARE_REGISTRY_SPARQL_HOST}:{SOFTWARE_REGISTRY_SPARQL_PORT}/{SOFTWARE_REGISTRY_DATASET}/sparql"
SOFTWARE_REGISTRY_UPDATE_ENDPOINT = f"http://{SOFTWARE_REGISTRY_SPARQL_HOST}:{SOFTWARE_REGISTRY_SPARQL_PORT}/{SOFTWARE_REGISTRY_DATASET}/update"
FUSEKI_USER = os.environ.get("FUSEKI_USER", "admin")
FUSEKI_PASSWORD = os.environ.get("FUSEKI_PASSWORD", "admin")

SOFTWARE_SPARQL_PREFIXES = """
PREFIX ersmeta: <https://nfdi4energy.github.io/ERSmeta/#ersmeta:>
PREFIX schema: <http://schema.org/>
PREFIX codemeta: <https://codemeta.github.io/terms/>
PREFIX okn: <https://w3id.org/okn/o/sd#>
PREFIX nfdi4energy: <https://nfdi4energy.github.io/ERSmeta/#ersmeta:>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
"""

ERSMETA_URI_BASE = "http://example.org/software/"


def escape_sparql_literal(s: str) -> str:
    """Escape a string for use in a SPARQL RDF literal."""
    return s.replace("\\", "\\\\").replace('"', '\\"')


def _build_software_uri(software_id: str) -> str:
    """Build the full RDF URI for a software entry."""
    return f"{ERSMETA_URI_BASE}{software_id}"


def execute_sparql_query(sparql_query: str) -> dict:
    """
    Execute a SPARQL SELECT query against the oeplatform Fuseki server.

    Args:
        sparql_query: The SPARQL query string

    Returns:
        dict: The JSON response from Fuseki

    Raises:
        ValueError: If the query fails
    """
    if not sparql_query:
        raise ValueError("Missing SPARQL query")

    endpoint_url = SOFTWARE_REGISTRY_SPARQL_ENDPOINT
    if not endpoint_url:
        raise ValueError("SOFTWARE_REGISTRY_SPARQL_ENDPOINT is not configured")

    headers = {
        "Content-Type": "application/sparql-query",
        "Accept": "application/sparql-results+json",
    }

    response = requests.post(
        endpoint_url,
        data=sparql_query.encode("utf-8"),
        headers=headers,
        auth=(FUSEKI_USER, FUSEKI_PASSWORD),
        timeout=30,
    )

    if response.status_code != 200:
        logger.error(f"SPARQL query failed: {response.status_code} - {response.text}")
        raise ValueError(
            f"SPARQL query failed with status {response.status_code}: {response.text[:200]}"
        )

    return response.json()


def execute_sparql_update(sparql_update: str) -> bool:
    """
    Execute a SPARQL UPDATE (INSERT/DELETE) against the Fuseki server.

    Args:
        sparql_update: The SPARQL update string

    Returns:
        bool: True on success

    Raises:
        ValueError: If the update fails
    """
    if not sparql_update:
        raise ValueError("Missing SPARQL update")

    endpoint_url = SOFTWARE_REGISTRY_UPDATE_ENDPOINT
    if not endpoint_url:
        raise ValueError("SOFTWARE_REGISTRY_UPDATE_ENDPOINT is not configured")

    headers = {
        "Content-Type": "application/sparql-update",
        "Accept": "application/sparql-results+json",
    }

    response = requests.post(
        endpoint_url,
        data=sparql_update.encode("utf-8"),
        headers=headers,
        auth=(FUSEKI_USER, FUSEKI_PASSWORD),
        timeout=30,
    )

    if response.status_code not in (200, 204):
        logger.error(f"SPARQL update failed: {response.status_code} - {response.text}")
        raise ValueError(
            f"SPARQL update failed with status {response.status_code}: {response.text[:200]}"
        )

    return True


def get_all_software(
    software_type: Optional[str] = None,
    programming_language: Optional[str] = None,
    application_category: Optional[str] = None,
    name_contains: Optional[str] = None,
    limit: int = 1000,
    offset: int = 0,
) -> list[dict]:
    """
    Fetch all software entries from the Fuseki server.

    Args:
        software_type: Filter by software type (e.g., "Model", "Framework")
        programming_language: Filter by programming language
        application_category: Filter by application category
        name_contains: Filter by name substring
        limit: Maximum number of results
        offset: Offset for pagination

    Returns:
        List of software entries as dictionaries
    """
    filters = []
    if software_type:
        filters.append(f'CONTAINS(LCASE(?types), LCASE("{software_type}"))')
    if programming_language:
        filters.append(
            f'CONTAINS(LCASE(?languages), LCASE("{programming_language}"))'
        )
    if application_category:
        filters.append(
            f'CONTAINS(LCASE(?categories), LCASE("{application_category}"))'
        )
    if name_contains:
        filters.append(f'CONTAINS(LCASE(?softwareName), LCASE("{name_contains}"))')

    filter_clause = " && ".join(filters) if filters else "1=1"

    sparql = f"""
{SOFTWARE_SPARQL_PREFIXES}

SELECT ?software
       ?softwareName
       (GROUP_CONCAT(DISTINCT ?softwareType; separator=", ") AS ?types)
       (GROUP_CONCAT(DISTINCT ?programmingLanguage; separator=", ") AS ?languages)
       (GROUP_CONCAT(DISTINCT ?keyword; separator=", ") AS ?keywords)
       (GROUP_CONCAT(DISTINCT ?applicationCategory; separator=", ") AS ?categories)
       (GROUP_CONCAT(DISTINCT ?developmentStatus; separator=", ") AS ?statuses)
       (GROUP_CONCAT(DISTINCT ?license; separator=", ") AS ?licenses)
       ?description
       ?softwareVersion
       ?downloadUrl
       ?codeRepository
       ?documentationUrl
       ?url
       ?operatingSystem
       ?dateCreated
       ?dateModified
       ?sourceType
       ?isAccessibleForFree
       (GROUP_CONCAT(DISTINCT ?contributorGivenName; separator="|||") AS ?contributorGivenNames)
       (GROUP_CONCAT(DISTINCT ?contributorFamilyName; separator="|||") AS ?contributorFamilyNames)
       (GROUP_CONCAT(DISTINCT ?contributorEmail; separator="|||") AS ?contributorEmails)
       (GROUP_CONCAT(DISTINCT ?contributorIdentifier; separator="|||") AS ?contributorIdentifiers)
       (GROUP_CONCAT(DISTINCT ?contributorRoleName; separator="|||") AS ?contributorRoleNames)
WHERE {{
  ?software a ersmeta:EnergyResearchSoftware ;
           schema:name ?softwareName .

  OPTIONAL {{ ?software schema:softwareVersion ?softwareVersion }}
  OPTIONAL {{ ?software schema:description ?description }}
  OPTIONAL {{ ?software nfdi4energy:sourceType ?sourceType }}
  OPTIONAL {{ ?software ersmeta:softwareType ?softwareType }}
  OPTIONAL {{ ?software schema:programmingLanguage ?programmingLanguage }}
  OPTIONAL {{ ?software schema:keywords ?keyword }}
  OPTIONAL {{ ?software schema:applicationCategory ?applicationCategory }}
  OPTIONAL {{ ?software codemeta:developmentStatus ?developmentStatus }}
  OPTIONAL {{ ?software schema:downloadUrl ?downloadUrl }}
  OPTIONAL {{ ?software schema:codeRepository ?codeRepository }}
  OPTIONAL {{ ?software okn:hasDocumentation ?documentationUrl }}
  OPTIONAL {{ ?software schema:url ?url }}
  OPTIONAL {{ ?software schema:operatingSystem ?operatingSystem }}
  OPTIONAL {{ ?software schema:dateCreated ?dateCreated }}
  OPTIONAL {{ ?software schema:dateModified ?dateModified }}
  OPTIONAL {{ ?software schema:license ?license }}
  OPTIONAL {{ ?software schema:isAccessibleForFree ?isAccessibleForFree }}
  OPTIONAL {{
    ?software schema:contributor ?contributor .
    ?contributor schema:givenName ?contributorGivenName .
  }}
  OPTIONAL {{
    ?software schema:contributor ?contributor .
    ?contributor schema:familyName ?contributorFamilyName .
  }}
  OPTIONAL {{
    ?software schema:contributor ?contributor .
    ?contributor schema:email ?contributorEmail .
  }}
  OPTIONAL {{
    ?software schema:contributor ?contributor .
    ?contributor schema:identifier ?contributorIdentifier .
  }}
  OPTIONAL {{
    ?software schema:contributor ?contributor .
    ?contributor schema:roleName ?contributorRoleName .
  }}

  FILTER({filter_clause})
}}
GROUP BY ?software ?softwareName ?description ?softwareVersion ?downloadUrl
         ?codeRepository ?documentationUrl ?url ?operatingSystem ?dateCreated
         ?dateModified ?sourceType ?isAccessibleForFree
LIMIT {limit}
OFFSET {offset}
"""

    result = execute_sparql_query(sparql)

    software_list = []
    if result.get("results", {}).get("bindings"):
        for binding in result["results"]["bindings"]:
            entry = {}
            for key, value in binding.items():
                if key == "software":
                    entry[key] = value.get("value", "").split("/")[-1]
                else:
                    entry[key] = value.get("value", "")
            software_list.append(entry)

    return software_list


def get_software_by_id(software_id: str) -> Optional[dict]:
    """
    Fetch a single software entry by its ID.

    The software_id may be URL-encoded (e.g., from a URL path parameter).
    It is decoded before being used in the SPARQL query.

    Contributors are returned as 5 parallel |||-separated strings (one per
    Person entity), one each for givenName, familyName, email, identifier,
    and roleName. The API layer reconstructs nested Person objects from
    these parallel arrays.

    Args:
        software_id: The software identifier (URL-encoded or plain, e.g., "balmorel")

    Returns:
        Software entry dict or None if not found
    """
    software_id = unquote(software_id)

    sparql = f"""
{SOFTWARE_SPARQL_PREFIXES}

SELECT ?software
       ?softwareName
       (GROUP_CONCAT(DISTINCT ?softwareType; separator=", ") AS ?types)
       (GROUP_CONCAT(DISTINCT ?programmingLanguage; separator=", ") AS ?languages)
       (GROUP_CONCAT(DISTINCT ?keyword; separator=", ") AS ?keywords)
       (GROUP_CONCAT(DISTINCT ?applicationCategory; separator=", ") AS ?categories)
       (GROUP_CONCAT(DISTINCT ?developmentStatus; separator=", ") AS ?statuses)
       (GROUP_CONCAT(DISTINCT ?license; separator=", ") AS ?licenses)
       (GROUP_CONCAT(DISTINCT ?softwareReq; separator=", ") AS ?requirements)
       ?description
       ?softwareVersion
       ?downloadUrl
       ?codeRepository
       ?documentationUrl
       ?url
       ?operatingSystem
       ?dateCreated
       ?dateModified
       ?sourceType
       ?isAccessibleForFree
       (GROUP_CONCAT(DISTINCT ?contributorGivenName; separator="|||") AS ?contributorGivenNames)
       (GROUP_CONCAT(DISTINCT ?contributorFamilyName; separator="|||") AS ?contributorFamilyNames)
       (GROUP_CONCAT(DISTINCT ?contributorEmail; separator="|||") AS ?contributorEmails)
       (GROUP_CONCAT(DISTINCT ?contributorIdentifier; separator="|||") AS ?contributorIdentifiers)
       (GROUP_CONCAT(DISTINCT ?contributorRoleName; separator="|||") AS ?contributorRoleNames)
WHERE {{
  ?software a ersmeta:EnergyResearchSoftware ;
           schema:name ?softwareName .

  FILTER(STR(?software) = CONCAT("{ERSMETA_URI_BASE}", "{escape_sparql_literal(software_id)}"))

  OPTIONAL {{ ?software schema:softwareVersion ?softwareVersion }}
  OPTIONAL {{ ?software schema:description ?description }}
  OPTIONAL {{ ?software nfdi4energy:sourceType ?sourceType }}
  OPTIONAL {{ ?software ersmeta:softwareType ?softwareType }}
  OPTIONAL {{ ?software schema:programmingLanguage ?programmingLanguage }}
  OPTIONAL {{ ?software schema:keywords ?keyword }}
  OPTIONAL {{ ?software schema:applicationCategory ?applicationCategory }}
  OPTIONAL {{ ?software codemeta:developmentStatus ?developmentStatus }}
  OPTIONAL {{ ?software schema:downloadUrl ?downloadUrl }}
  OPTIONAL {{ ?software schema:codeRepository ?codeRepository }}
  OPTIONAL {{ ?software okn:hasDocumentation ?documentationUrl }}
  OPTIONAL {{ ?software schema:url ?url }}
  OPTIONAL {{ ?software schema:operatingSystem ?operatingSystem }}
  OPTIONAL {{ ?software schema:dateCreated ?dateCreated }}
  OPTIONAL {{ ?software schema:dateModified ?dateModified }}
  OPTIONAL {{ ?software schema:license ?license }}
  OPTIONAL {{ ?software schema:isAccessibleForFree ?isAccessibleForFree }}
  OPTIONAL {{ ?software schema:softwareRequirements ?softwareReq }}
  OPTIONAL {{
    ?software schema:contributor ?contributor .
    ?contributor schema:givenName ?contributorGivenName .
  }}
  OPTIONAL {{
    ?software schema:contributor ?contributor .
    ?contributor schema:familyName ?contributorFamilyName .
  }}
  OPTIONAL {{
    ?software schema:contributor ?contributor .
    ?contributor schema:email ?contributorEmail .
  }}
  OPTIONAL {{
    ?software schema:contributor ?contributor .
    ?contributor schema:identifier ?contributorIdentifier .
  }}
  OPTIONAL {{
    ?software schema:contributor ?contributor .
    ?contributor schema:roleName ?contributorRoleName .
  }}
}}
GROUP BY ?software ?softwareName ?description ?softwareVersion ?downloadUrl
         ?codeRepository ?documentationUrl ?url ?operatingSystem ?dateCreated
         ?dateModified ?sourceType ?isAccessibleForFree
LIMIT 1
"""

    result = execute_sparql_query(sparql)

    if result.get("results", {}).get("bindings"):
        binding = result["results"]["bindings"][0]
        entry = {}
        for key, value in binding.items():
            if key == "software":
                entry[key] = value.get("value", "").split("/")[-1]
            else:
                entry[key] = value.get("value", "")
        return entry

    return None


def _map_field_to_predicate(field: str) -> str:
    """Map a flat field name to its RDF predicate URI."""
    field_map = {
        "softwareName": "schema:name",
        "softwareVersion": "schema:softwareVersion",
        "description": "schema:description",
        "softwareType": "ersmeta:softwareType",
        "programmingLanguage": "schema:programmingLanguage",
        "keywords": "schema:keywords",
        "applicationCategory": "schema:applicationCategory",
        "developmentStatus": "codemeta:developmentStatus",
        "downloadUrl": "schema:downloadUrl",
        "codeRepository": "schema:codeRepository",
        "documentationUrl": "okn:hasDocumentation",
        "url": "schema:url",
        "operatingSystem": "schema:operatingSystem",
        "dateCreated": "schema:dateCreated",
        "dateModified": "schema:dateModified",
        "license": "schema:license",
        "isAccessibleForFree": "schema:isAccessibleForFree",
        "sourceType": "nfdi4energy:sourceType",
        "requirements": "schema:softwareRequirements",
        "types": "ersmeta:softwareType",
        "languages": "schema:programmingLanguage",
        "statuses": "codemeta:developmentStatus",
        "licenses": "schema:license",
        "categories": "schema:applicationCategory",
    }
    return field_map.get(field, f"schema:{field}")


def _escape_sparql_string(value: str) -> str:
    """Escape a string for use as a SPARQL Turtle double-quoted literal.

    Replaces all control characters (U+0000 to U+001F) with \\uXXXX Unicode
    escapes, then escapes backslashes and double-quotes for Turtle quoting.
    Order: control chars first, then backslash, then quote — to avoid
    double-escaping (e.g., \\u000D must not become \\\\u000D).
    """
    result = []
    for c in value:
        if ord(c) < 0x20:
            result.append(f"\\u{ord(c):04X}")
        else:
            result.append(c)
    value = "".join(result)
    value = value.replace("\\", "\\\\").replace('"', '\\"')
    return value


def _format_value(value: str, predicate: str) -> str:
    """Format a value as an RDF string literal for SPARQL Turtle.

    URL-like values (http://, https://) are formatted as raw URI references
    in angle brackets. All other values are quoted as string literals with
    control characters, backslashes, and quotes properly escaped.
    """
    if predicate.startswith("schema:isAccessibleForFree"):
        return '"true"^^xsd:boolean' if value.lower() in ("true", "yes", "1") else '"false"^^xsd:boolean'
    if predicate in ("schema:dateCreated", "schema:dateModified"):
        escaped = _escape_sparql_string(value)
        return f'"{escaped}"^^xsd:date'
    if value.startswith("http://") or value.startswith("https://"):
        return f"<{value}>"
    escaped = _escape_sparql_string(value)
    return f'"{escaped}"'


def _format_array_field(values: list, predicate: str) -> list[str]:
    """Format a list of values as separate RDF triple objects with the same predicate.

    Each element is passed through _format_value to handle URI detection,
    boolean/date typing, and escaping. Returns one formatted object per element.
    """
    return [_format_value(str(v), predicate) for v in values]


def _format_triple(subject_uri: str, predicate: str, obj: str) -> str:
    """Format a single RDF triple as a Turtle string."""
    return f"  {subject_uri} {predicate} {obj} ."



def build_ersmeta_graph(software_id: str, metadata: dict) -> str:
    """
    Convert a flat metadata dict to predicate-object lines for use in a
    SPARQL INSERT DATA block using Turtle abbreviated syntax.

    The subject URI is NOT included — the caller (write_software_metadata)
    provides it once, and this function returns only the predicate-object
    pairs chained with semicolons and ending with a period.

    Fields containing complex nested objects (dicts/lists) that cannot be
    serialized as simple RDF string literals are skipped. These require
    proper nested RDF encoding (e.g., schema:Person for contributors).

    TODO: The following fields cannot be round-tripped through the current
    write path and need proper nested RDF encoding to be fixed:
      - author, maintainer         -> schema:Person entities
      - contributor                -> schema:Person entities
      - referencePublication,
        usedInPublication          -> schema:CreativeWork entities
      - preferredCitation          -> schema:CreativeWork/ScholarlyArticle
      - sdLicense, sdPublisher     -> schema:Organization/CreativeWork
      - metadataVersion, @type,
        @context                   -> ERSMeta structural fields

    Args:
        software_id: The software identifier (used to build subject URI)
        metadata: Flat key-value dict of software metadata

    Returns:
        str: Predicate-object lines in abbreviated Turtle format, e.g.:
             "  schema:name \"Foo\" ;\n  schema:version \"1.0\" ."
             Returns empty string if no writeable fields found.
    """
    lines = []
    for field, value in metadata.items():
        if not value or value == "None":
            continue

        if field in (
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
            continue

        predicate = _map_field_to_predicate(field)
        if isinstance(value, list):
            for fv in _format_array_field(value, predicate):
                lines.append(f"  {predicate} {fv}")
        else:
            formatted_value = _format_value(str(value), predicate)
            lines.append(f"  {predicate} {formatted_value}")

    if not lines:
        return ""

    result = lines[0] + " ;\n"
    for line in lines[1:]:
        result += line + " ;\n"
    result += lines[-1] + " ."

    return result


def write_software_metadata(software_id: str, metadata: dict) -> bool:
    """
    Write (full replace) software metadata to the Fuseki store.

    First deletes all existing triples about this software, then inserts
    the new metadata.

    Args:
        software_id: The software identifier (URL-decoded)
        metadata: Flat key-value dict of software metadata

    Returns:
        bool: True on success

    Raises:
        ValueError: If the SPARQL update fails
    """
    software_id = unquote(software_id)
    subject_uri = _build_software_uri(software_id)

    delete_query = f"""
{SOFTWARE_SPARQL_PREFIXES}
DELETE {{ <{subject_uri}> ?p ?o }}
WHERE {{ <{subject_uri}> ?p ?o }};
"""
    execute_sparql_update(delete_query)

    graph = build_ersmeta_graph(software_id, metadata)
    if not graph:
        return True

    # Abbreviated INSERT DATA: subject appears once with class assertion,
    # then all predicate-object pairs follow chained with semicolons
    insert_query = f"""
{SOFTWARE_SPARQL_PREFIXES}
INSERT DATA {{
  <{subject_uri}> a ersmeta:EnergyResearchSoftware ;
{graph}
}}
"""
    execute_sparql_update(insert_query)
    return True


def delete_software_metadata(software_id: str) -> bool:
    """
    Delete all metadata for a software entry from the Fuseki store.

    Args:
        software_id: The software identifier (URL-decoded)

    Returns:
        bool: True on success
    """
    software_id = unquote(software_id)
    subject_uri = _build_software_uri(software_id)

    delete_query = f"""
{SOFTWARE_SPARQL_PREFIXES}
DELETE WHERE {{ <{subject_uri}> ?p ?o }};
"""
    execute_sparql_update(delete_query)
    return True