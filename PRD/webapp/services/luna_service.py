from pathlib import Path

import requests
from psycopg2.extras import RealDictCursor


PROJECT_ROOT = Path(__file__).resolve().parents[2]
LUNA_PROMPT_PATH = PROJECT_ROOT / "MD" / "LUNA_SUBURB_REPORT_PROMPT.md"


def _suburb_slug(suburb: str) -> str:
    return "-".join(suburb.lower().replace("/", " ").split())


def _state_slug(state: str) -> str:
    return {
        "NEW SOUTH WALES": "nsw",
        "VICTORIA": "vic",
        "QUEENSLAND": "qld",
        "SOUTH AUSTRALIA": "sa",
        "WESTERN AUSTRALIA": "wa",
        "TASMANIA": "tas",
        "AUSTRALIAN CAPITAL TERRITORY": "act",
        "NORTHERN TERRITORY": "nt",
        "NSW": "nsw",
        "VIC": "vic",
        "QLD": "qld",
        "SA": "sa",
        "WA": "wa",
        "TAS": "tas",
        "ACT": "act",
        "NT": "nt",
    }.get(state.strip().upper(), state.strip().lower())


def _state_abbreviation(state: str) -> str:
    """Normalize state input (full name or abbreviation) to 2-3 letter abbreviation."""
    return {
        "NEW SOUTH WALES": "NSW",
        "VICTORIA": "VIC",
        "QUEENSLAND": "QLD",
        "SOUTH AUSTRALIA": "SA",
        "WESTERN AUSTRALIA": "WA",
        "TASMANIA": "TAS",
        "AUSTRALIAN CAPITAL TERRITORY": "ACT",
        "NORTHERN TERRITORY": "NT",
        "NSW": "NSW",
        "VIC": "VIC",
        "QLD": "QLD",
        "SA": "SA",
        "WA": "WA",
        "TAS": "TAS",
        "ACT": "ACT",
        "NT": "NT",
    }.get(state.strip().upper(), state.strip().upper())


def _database_context(conn, suburb: str, postcode: str, state: str) -> dict:
    suburb_slug = _suburb_slug(suburb)
    state_slug = _state_slug(state)
    state_abbr = _state_abbreviation(state)
    context = {
        "suburb": suburb,
        "postcode": postcode,
        "state": state,
        "normalized_state_abbreviation": state_abbr,
        "schools": [],
        "naplan": [],
        "demographics_source": {
            "name": "Australian Bureau of Statistics",
            "url": "https://www.abs.gov.au/census/find-census-data/quickstats/2021/",
        },
        "market_sources": {
            "realestate": {
                "name": "Realestate.com.au",
                "url": f"https://www.realestate.com.au/{state_slug}/{suburb_slug}-{postcode}/",
                "purpose": "Suburb house/unit sale medians and weekly rental medians",
            },
            "domain": {
                "name": "Domain",
                "url": f"https://www.domain.com.au/suburb-profile/{suburb_slug}-{state_slug}-{postcode}",
                "purpose": "Suburb house/unit sale medians and weekly rental medians",
            },
        },
    }

    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT DISTINCT acara_sml_id, school_name, suburb, state, postcode, school_sector,
                   school_type, year_range, icsea, icsea_percentile,
                   total_enrolments, school_url
            FROM gnaf.school_profile_2025
            WHERE UPPER(TRIM(REGEXP_REPLACE(suburb, '\s+', ' ', 'g')))
                  = UPPER(TRIM(REGEXP_REPLACE(%s, '\s+', ' ', 'g')))
              AND (%s = '' OR postcode::text = %s)
              AND (%s = '' OR UPPER(state) = UPPER(%s))
            ORDER BY school_name
            LIMIT 30
            """,
            (suburb, postcode, postcode, state_abbr, state_abbr),
        )
        schools = cur.fetchall()
        context["schools"] = [dict(row) for row in schools]

        if schools:
            ids = [int(row["acara_sml_id"]) for row in schools if row.get("acara_sml_id")]
            if ids:
                cur.execute(
                    """
                    SELECT acara_sml_id, school_name, calendar_year, year_level,
                           reading, writing, numeracy, grammar, spelling
                    FROM gnaf.school_naplan
                    WHERE acara_sml_id = ANY(%s)
                    ORDER BY calendar_year DESC, school_name, year_level
                    """,
                    (ids,),
                )
                context["naplan"] = [dict(row) for row in cur.fetchall()]

    context["context_counts"] = {
        "schools": len(context["schools"]),
        "naplan": len(context["naplan"]),
    }

    return context


def build_suburb_luna_report(conn, api_key: str, suburb: str,
                             postcode: str, state: str) -> dict:
    context = _database_context(conn, suburb, postcode, state)
    model = "gpt-6-luna"
    if not LUNA_PROMPT_PATH.exists():
        raise RuntimeError("Luna prompt template is missing")

    import json
    from datetime import date

    prompt = LUNA_PROMPT_PATH.read_text(encoding="utf-8")
    replacements = {
        "{{SUBURB}}": suburb,
        "{{STATE}}": state,
        "{{POSTCODE}}": postcode,
        "{{SUBURB_SLUG}}": _suburb_slug(suburb),
        "{{STATE_SLUG}}": _state_slug(state),
        "{{AS_OF_DATE}}": date.today().isoformat(),
        "{{GROUNDING_DATA}}": json.dumps(context, default=str, ensure_ascii=False, indent=2),
    }
    for placeholder, value in replacements.items():
        prompt = prompt.replace(placeholder, value)

    response = requests.post(
        "https://api.openai.com/v1/responses",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "instructions": (
                "You are Luna, a factual Australian property research assistant. "
                "Prefer the supplied database over web data. Add citations for web claims "
                "and never present generated estimates as official records."
            ),
            "input": prompt,
            "tools": [{"type": "web_search_preview"}],
            "reasoning": {"effort": "low"},
            "max_output_tokens": 5200,
        },
        timeout=100,
    )
    if not response.ok:
        try:
            error_payload = response.json()
        except requests.JSONDecodeError:
            error_payload = {"error": {"message": response.text}}
        message = error_payload.get("error", {}).get("message")
        if not message:
            message = str(error_payload)
        raise RuntimeError(f"OpenAI API {response.status_code}: {message}")
    payload = response.json()

    text = payload.get("output_text")
    if not text:
        text_parts = []
        for item in payload.get("output", []):
            if item.get("type") != "message":
                continue
            for content in item.get("content", []):
                if content.get("type") == "output_text":
                    text_parts.append(content.get("text", ""))
        text = "\n".join(text_parts).strip()

    if not text:
        raise RuntimeError("Luna returned no report text")

    return {
        "suburb": suburb,
        "postcode": postcode,
        "state": state,
        "model": model,
        "report": text,
        "grounding": context,
    }
