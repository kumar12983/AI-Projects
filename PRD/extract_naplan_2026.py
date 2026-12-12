#!/usr/bin/env python3
"""Export 2026 NAPLAN school averages from My School to CSV.

ACARA requires acceptance of the My School terms of use. The scraper is
intended only for personal, private, non-commercial educational use.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


BASE_URL = "https://myschool.edu.au"
SEARCH_ENDPOINT = (
    "/content/acara-myschool/au/en/school-search/jcr:content/"
    "root/container/school_search_result.json"
)
NAPLAN_ENDPOINT = (
    "/content/acara-myschool/au/en/school/naplan/results/jcr:content/"
    "root/container/globalconfig_1719137697.result_naplan.json"
)
STATES = ("NSW", "Vic", "Qld", "SA", "WA", "Tas", "NT", "ACT")
DOMAINS = ("Reading", "Writing", "Numeracy", "Grammar", "Spelling")
FIELDNAMES = (
    "ACARA School ID",
    "School Name",
    "Year",
    "Reading",
    "Writing",
    "Numeracy",
    "Grammar",
    "Spelling",
)


class FetchError(RuntimeError):
    pass


class ChallengeRequired(FetchError):
    pass


class MySchoolClient:
    def __init__(
        self,
        delay: float,
        timeout: float,
        retries: int,
        user_agent: str,
        cookie_header: str,
    ) -> None:
        self.delay = delay
        self.timeout = timeout
        self.retries = retries
        self.last_request_at = 0.0
        self.opener = urllib.request.build_opener()
        self.opener.addheaders = [
            (
                "User-Agent",
                user_agent,
            ),
            ("Referer", BASE_URL + "/"),
            ("Cookie", cookie_header),
            ("Accept", "application/json"),
        ]

    def get_json(self, endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
        url = BASE_URL + endpoint + "?" + urllib.parse.urlencode(params)
        wait = self.delay - (time.monotonic() - self.last_request_at)
        if wait > 0:
            time.sleep(wait)

        last_error: BaseException | None = None
        for attempt in range(self.retries + 1):
            try:
                self.last_request_at = time.monotonic()
                with self.opener.open(url, timeout=self.timeout) as response:
                    payload = response.read()
                data = json.loads(payload.decode("utf-8"))
                if not isinstance(data, dict):
                    raise FetchError(f"Expected a JSON object from {url}")
                return data
            except urllib.error.HTTPError as exc:
                last_error = exc
                error_body = exc.read().decode("utf-8", errors="replace")
                if exc.code == 429 and (
                    '"Challenge Required"' in error_body
                    or '"challengeType"' in error_body
                ):
                    retry_after = exc.headers.get("Retry-After", "unknown")
                    raise ChallengeRequired(
                        "My School requires a security challenge before more API "
                        "requests. Open a school page in a normal browser, complete "
                        "the challenge, then rerun this script with your browser "
                        "session cookies using --cookie-header or --cookie-file. "
                        "Retry-After reported by server: "
                        f"{retry_after} seconds. Your CSV progress will be resumed "
                        "automatically."
                    ) from exc
                retryable = exc.code in (408, 429, 500, 502, 503, 504)
                if not retryable or attempt >= self.retries:
                    break
                retry_after = exc.headers.get("Retry-After")
                try:
                    pause = max(
                        float(retry_after or "0"),
                        min(300, 5 * (2**attempt)),
                    )
                except ValueError:
                    pause = min(300, 5 * (2**attempt))
                print(
                    f"HTTP {exc.code}; retrying in {pause:.1f}s "
                    f"({attempt + 1}/{self.retries})",
                    file=sys.stderr,
                )
                time.sleep(pause)
            except (
                urllib.error.URLError,
                TimeoutError,
                json.JSONDecodeError,
                UnicodeDecodeError,
            ) as exc:
                last_error = exc
                if attempt >= self.retries:
                    break
                pause = min(300, 5 * (2**attempt))
                print(
                    f"Request failed: {exc}; retrying in {pause:.1f}s "
                    f"({attempt + 1}/{self.retries})",
                    file=sys.stderr,
                )
                time.sleep(pause)

        raise FetchError(f"Unable to fetch {url}: {last_error}") from last_error


def discover_schools(
    client: MySchoolClient, states: tuple[str, ...], progress: bool = True
) -> list[dict[str, str]]:
    schools: dict[str, dict[str, str]] = {}
    for state in states:
        page = 1
        while True:
            params = {
                "FormPosted": "True",
                "SchoolSearchQuery": "",
                "SchoolSector": "",
                "SchoolType": "",
                "State": state,
                "pageNumber": page,
            }
            data = client.get_json(SEARCH_ENDPOINT, params)
            response = data.get("response", {})
            docs = response.get("docs", [])
            if not isinstance(docs, list):
                raise FetchError(f"Malformed school-search response for {state}")
            for school in docs:
                school_id = str(school.get("SML_ID", "")).strip()
                if not school_id:
                    continue
                schools.setdefault(
                    school_id,
                    {
                        "id": school_id,
                        "name": str(school.get("SchoolName", "")).strip(),
                    },
                )
            num_found = int(response.get("numFound", 0))
            start = int(response.get("start", (page - 1) * 20))
            if progress:
                print(
                    f"Discovered {state} page {page}: "
                    f"{min(start + len(docs), num_found)}/{num_found}",
                    file=sys.stderr,
                )
            if not docs or start + len(docs) >= num_found:
                break
            page += 1
    return [schools[key] for key in sorted(schools, key=lambda value: int(value))]


def extract_rows(client: MySchoolClient, school_id: str, result_year: int) -> list[dict[str, Any]]:
    data = client.get_json(NAPLAN_ENDPOINT, {"sml_id": school_id})
    response = data.get("response", {})
    if not isinstance(response, dict):
        raise FetchError(f"Malformed NAPLAN response for school {school_id}")

    school_info = response.get("SchoolInfo") or {}
    profile = response.get("Profile") or {}
    school_name = school_info.get("SchoolName") or profile.get("SchoolName") or ""
    numbers = response.get("Numbers") or []
    if not isinstance(numbers, list):
        raise FetchError(f"Malformed NAPLAN results for school {school_id}")

    years: dict[int, dict[str, Any]] = {}
    for result in numbers:
        if int(result.get("CAL_YR", 0) or 0) != result_year:
            continue
        year = int(result.get("YearLevel_ID", 0) or 0)
        if year not in (3, 5, 7, 9):
            continue
        domain = str(result.get("Domain_Desc", "")).replace("& Punctuation", "").strip()
        if "Grammar" in domain:
            domain = "Grammar"
        if domain not in DOMAINS:
            continue
        years.setdefault(year, {})[domain] = result.get("SchoolAvg")

    rows: list[dict[str, Any]] = []
    for year in sorted(years):
        scores = years[year]
        rows.append(
            {
                "ACARA School ID": school_id,
                "School Name": school_name,
                "Year": year,
                **{domain: scores.get(domain, "") for domain in DOMAINS},
            }
        )
    return rows


def load_existing_ids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        return {
            row["ACARA School ID"].strip()
            for row in reader
            if row.get("ACARA School ID")
        }


def checkpoint_path(output_path: Path) -> Path:
    return output_path.with_suffix(output_path.suffix + ".done")


def school_cache_path(output_path: Path) -> Path:
    return output_path.with_suffix(output_path.suffix + ".schools.json")


def load_done_ids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {
        school_id.strip()
        for school_id in path.read_text(encoding="utf-8").splitlines()
        if school_id.strip()
    }


def save_done_id(path: Path, school_id: str) -> None:
    with path.open("a", encoding="utf-8") as file:
        file.write(school_id + "\n")


def load_school_cache(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError(f"Invalid school cache: {path}")
    return [
        {"id": str(item["id"]), "name": str(item.get("name", ""))}
        for item in payload
        if isinstance(item, dict) and item.get("id")
    ]


def save_school_cache(path: Path, schools: list[dict[str, str]]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(schools, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary.replace(path)


def write_rows(path: Path, rows: list[dict[str, Any]], append: bool) -> None:
    write_header = not append or not path.exists() or path.stat().st_size == 0
    with path.open("a" if append else "w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDNAMES)
        if write_header:
            writer.writeheader()
        writer.writerows(rows)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export 2026 NAPLAN averages for Australian schools to CSV."
    )
    parser.add_argument("--output", type=Path, default=Path("naplan_2026.csv"))
    parser.add_argument(
        "--accept-terms",
        action="store_true",
        help="Confirm you accept My School's terms and permitted non-commercial use.",
    )
    parser.add_argument(
        "--state",
        action="append",
        choices=STATES,
        dest="states",
        help="Limit extraction to a state/territory; repeat as needed.",
    )
    parser.add_argument(
        "--school-id",
        action="append",
        help="Extract only this ACARA SML school ID; repeat as needed.",
    )
    parser.add_argument(
        "--max-schools",
        type=int,
        help="Stop after this many discovered or supplied schools (useful for testing).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=2.0,
        help="Minimum delay between requests (default: 2 seconds).",
    )
    parser.add_argument("--timeout", type=float, default=30)
    parser.add_argument("--retries", type=int, default=5)
    parser.add_argument(
        "--cookie-header",
        help=(
            "Full Cookie header value copied from a browser session "
            "(example: 'name=value; other=value')."
        ),
    )
    parser.add_argument(
        "--cookie-file",
        type=Path,
        help=(
            "Path to a text file containing the Cookie header value. "
            "If the file starts with 'Cookie:', that prefix is ignored."
        ),
    )
    parser.add_argument(
        "--user-agent",
        default="Mozilla/5.0 (compatible; NAPLAN-education-export/1.0)",
        help="HTTP User-Agent header value.",
    )
    parser.add_argument(
        "--refresh-schools",
        action="store_true",
        help="Re-download the school list instead of using the local cache.",
    )
    parser.add_argument(
        "--no-resume",
        action="store_true",
        help="Overwrite the CSV and do not skip school IDs already exported.",
    )
    args = parser.parse_args()
    if not args.accept_terms:
        parser.error(
            "read and accept the My School terms, then rerun with --accept-terms: "
            "https://myschool.edu.au/terms-of-use"
        )
    if args.delay < 0 or args.timeout <= 0 or args.retries < 0:
        parser.error("--delay, --timeout and --retries must be non-negative/positive")
    return args


def load_cookie_header(args: argparse.Namespace) -> str:
    cookie_parts: list[str] = []
    if args.cookie_header:
        cookie_parts.append(args.cookie_header.strip())
    if args.cookie_file:
        payload = args.cookie_file.read_text(encoding="utf-8").strip()
        if payload.lower().startswith("cookie:"):
            payload = payload.split(":", 1)[1].strip()
        if payload:
            cookie_parts.append(payload)

    combined = "; ".join(part for part in cookie_parts if part)
    if "TERMS_OF_USE_AGREED=" not in combined:
        if combined:
            combined = "TERMS_OF_USE_AGREED=1; " + combined
        else:
            combined = "TERMS_OF_USE_AGREED=1"
    return combined


def main() -> int:
    args = parse_args()
    client = MySchoolClient(
        args.delay,
        args.timeout,
        args.retries,
        args.user_agent,
        load_cookie_header(args),
    )
    if args.school_id:
        schools = [
            {"id": school_id.strip(), "name": ""}
            for school_id in dict.fromkeys(args.school_id)
            if school_id.strip()
        ]
    else:
        cache_file = school_cache_path(args.output)
        schools = [] if args.refresh_schools else load_school_cache(cache_file)
        if schools:
            print(f"Loaded {len(schools)} schools from {cache_file}", file=sys.stderr)
        else:
            schools = discover_schools(client, tuple(args.states or STATES))
            save_school_cache(cache_file, schools)
            print(f"Cached {len(schools)} schools in {cache_file}", file=sys.stderr)

    if args.max_schools is not None:
        schools = schools[: max(0, args.max_schools)]

    existing_ids = set() if args.no_resume else load_existing_ids(args.output)
    done_file = checkpoint_path(args.output)
    if args.no_resume:
        done_file.write_text("", encoding="utf-8")
    completed_ids = set() if args.no_resume else load_done_ids(done_file)
    existing_ids.update(completed_ids)
    append = not args.no_resume and args.output.exists()
    if args.no_resume or not append:
        write_rows(args.output, [], append=False)

    exported = 0
    skipped = 0
    for index, school in enumerate(schools, start=1):
        if school["id"] in existing_ids:
            skipped += 1
            continue
        rows = extract_rows(client, school["id"], 2026)
        for row in rows:
            if not row["School Name"]:
                row["School Name"] = school["name"]
        write_rows(args.output, rows, append=True)
        save_done_id(done_file, school["id"])
        existing_ids.add(school["id"])
        exported += len(rows)
        print(
            f"[{index}/{len(schools)}] {school['name'] or school['id']}: "
            f"{len(rows)} year rows",
            file=sys.stderr,
        )

    print(
        f"Wrote {exported} rows to {args.output}; skipped {skipped} existing schools."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FetchError, OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1)
