#!/usr/bin/env python3
"""Export NAPLAN scores by scraping My School result tables with Playwright.

Reads school IDs from a JSON file (default: naplan_2026.csv.schools.json)
and writes rows to CSV in the same schema as extract_naplan_2026.py.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from pathlib import Path
from typing import Any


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
DOMAINS = ("Reading", "Writing", "Numeracy", "Grammar", "Spelling")


class ExtractionError(RuntimeError):
    pass


class ServerUnavailableError(ExtractionError):
    pass


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export NAPLAN scores from My School pages via Playwright."
    )
    parser.add_argument(
        "--schools-json",
        type=Path,
        default=Path("naplan_2026.csv.schools.json"),
        help="Path to JSON file with school list (id, name).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("naplan_2026_playwright.csv"),
        help="Output CSV path.",
    )
    parser.add_argument(
        "--year",
        type=int,
        default=2026,
        help="NAPLAN results year to extract from the table page.",
    )
    parser.add_argument(
        "--max-schools",
        type=int,
        help="Limit number of schools for testing.",
    )
    parser.add_argument(
        "--no-resume",
        action="store_true",
        help="Overwrite output and ignore existing progress.",
    )
    parser.add_argument(
        "--headed",
        action="store_true",
        help="Run browser in headed mode (useful for challenge troubleshooting).",
    )
    parser.add_argument(
        "--persistent-context",
        action="store_true",
        help=(
            "Use a persistent Chromium profile so anti-bot/terms state can be "
            "reused across schools."
        ),
    )
    parser.add_argument(
        "--user-data-dir",
        type=Path,
        default=Path(".myschool-playwright-profile"),
        help="Chromium user data dir for --persistent-context mode.",
    )
    parser.add_argument(
        "--slow-mo-ms",
        type=int,
        default=0,
        help="Delay (ms) between Playwright actions (useful for headed troubleshooting).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.5,
        help="Delay between schools in seconds.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="Page timeout in seconds.",
    )
    parser.add_argument(
        "--retry-count",
        type=int,
        default=3,
        help="Retries for unverified or transiently unavailable schools.",
    )
    parser.add_argument(
        "--retry-delay",
        type=float,
        default=5.0,
        help="Delay between normal retries in seconds.",
    )
    parser.add_argument(
        "--server-error-delay",
        type=float,
        default=30.0,
        help="Delay after an HTTP 500/internal server error in seconds.",
    )
    parser.add_argument(
        "--accept-terms",
        action="store_true",
        help="Confirm you accept My School's terms and permitted non-commercial use.",
    )
    args = parser.parse_args()
    if not args.accept_terms:
        parser.error(
            "read and accept the My School terms, then rerun with --accept-terms: "
            "https://myschool.edu.au/terms-of-use"
        )
    if (
        args.delay < 0
        or args.timeout <= 0
        or args.slow_mo_ms < 0
        or args.retry_count < 1
        or args.retry_delay < 0
        or args.server_error_delay < 0
    ):
        parser.error(
            "--delay, --retry-delay and --server-error-delay must be non-negative; "
            "--timeout must be positive and --retry-count must be at least 1"
        )
    return args


def load_schools(path: Path) -> list[dict[str, str]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ExtractionError(f"Invalid school list JSON: {path}")
    schools: list[dict[str, str]] = []
    for row in payload:
        if not isinstance(row, dict):
            continue
        school_id = str(row.get("id", "")).strip()
        if not school_id:
            continue
        schools.append({"id": school_id, "name": str(row.get("name", "")).strip()})
    return schools


def checkpoint_path(output_path: Path) -> Path:
    return output_path.with_suffix(output_path.suffix + ".done")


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


def log_school_error(output_path: Path, school_id: str, school_name: str,
                     reason: str, url: str) -> None:
    error_path = output_path.with_suffix(output_path.suffix + ".server_errors.csv")
    write_header = not error_path.exists() or error_path.stat().st_size == 0
    with error_path.open("a", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=("ACARA School ID", "School Name", "Reason", "URL"),
        )
        if write_header:
            writer.writeheader()
        writer.writerow(
            {
                "ACARA School ID": school_id,
                "School Name": school_name,
                "Reason": reason,
                "URL": url,
            }
        )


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


def write_rows(path: Path, rows: list[dict[str, Any]], append: bool) -> None:
    write_header = not append or not path.exists() or path.stat().st_size == 0
    with path.open("a" if append else "w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDNAMES)
        if write_header:
            writer.writeheader()
        writer.writerows(rows)


def ensure_terms_accepted(page) -> None:
    title = page.get_by_role("heading", name="My School – terms of use")
    if title.count() == 0 or not title.first.is_visible():
        return

    checkbox = page.get_by_role("checkbox").first
    if not checkbox.is_checked():
        try:
            checkbox.check(force=True)
        except Exception:
            page.evaluate(
                """
                () => {
                  const el = document.querySelector('input[type="checkbox"][name="checkBoxTou"]')
                    || document.querySelector('input[type="checkbox"]');
                  if (!el) return false;
                  el.checked = true;
                  el.dispatchEvent(new Event('input', { bubbles: true }));
                  el.dispatchEvent(new Event('change', { bubbles: true }));
                  return true;
                }
                """
            )
    page.get_by_role("button", name=re.compile(r"^Accept$")).click()
    page.wait_for_timeout(1200)


def try_click_human_verification(page) -> bool:
    clicked = False
    page_selectors = (
        "button:has-text('Verify')",
        "button:has-text('verify')",
        "[role='button']:has-text('Verify')",
        "[role='button']:has-text('verify')",
        "label:has-text('Verify you are human')",
    )
    for selector in page_selectors:
        try:
            loc = page.locator(selector).first
            if loc.count() > 0 and loc.is_visible():
                loc.click(timeout=1000, force=True)
                clicked = True
        except Exception:
            continue

    for frame in page.frames:
        try:
            frame_url = frame.url or ""
        except Exception:
            frame_url = ""
        if "cloudflare" not in frame_url and "challenge" not in frame_url:
            continue

        frame_selectors = (
            "input[type='checkbox']",
            "button:has-text('Verify')",
            "button:has-text('verify')",
            "[role='button']:has-text('Verify')",
            "[role='button']:has-text('verify')",
            "label:has-text('Verify you are human')",
        )
        for selector in frame_selectors:
            try:
                loc = frame.locator(selector).first
                if loc.count() > 0 and loc.is_visible():
                    loc.click(timeout=1000, force=True)
                    clicked = True
            except Exception:
                continue
    return clicked


def wait_for_school_results_ready(page, timeout_ms: int) -> bool:
    deadline = time.monotonic() + (timeout_ms / 1000.0)
    while time.monotonic() < deadline:
        clicked_verify = False
        try:
            ensure_terms_accepted(page)
        except Exception:
            pass

        try:
            heading = page.get_by_role("heading", name="Student results")
            if heading.count() > 0 and heading.first.is_visible():
                return True
        except Exception:
            pass

        try:
            clicked_verify = try_click_human_verification(page)
        except Exception:
            clicked_verify = False

        status = page.evaluate(
            """
            () => {
              const text = (document.body?.innerText || '').toLowerCase();
              const title = (document.title || '').toLowerCase();
              return {
                checking: text.includes('checking your browser before accessing the site'),
                terms: text.includes('my school – terms of use') || text.includes('my school - terms of use'),
                verifyPrompt: text.includes("by clicking 'verify' below"),
                verifySuccess: text.includes('success!'),
                title500: title.includes('500') || title.includes('internal server error'),
                serverError: text.includes('internal server error')
                  || text.includes('http 500')
                  || text.includes('500 sorry')
                  || text.includes('we are working to rectify this issue')
              };
            }
            """
        )
        if not isinstance(status, dict):
            page.wait_for_timeout(1000)
            continue

        if status.get("terms"):
            page.wait_for_timeout(1200)
            continue
        if status.get("serverError") or status.get("title500"):
            raise ServerUnavailableError(
                "My School returned HTTP 500/internal server error"
            )
        if status.get("verifyPrompt") or status.get("verifySuccess"):
            if clicked_verify:
                page.wait_for_timeout(1200)
            else:
                page.wait_for_timeout(800)
            continue
        if status.get("checking"):
            page.wait_for_timeout(1500)
            continue
        page.wait_for_timeout(700)
    return False


def extract_table_rows(page, school_id: str, school_name: str, year: int) -> list[dict[str, Any]]:
    table_rows = page.evaluate(
        """
        () => {
          const cleanScore = (raw) => {
            const text = (raw || '').replace(/\\s+/g, ' ').trim();
            if (!text) return '';
            if (text === '-' || text === '—') return '-';
            const compact = text.replace(/\\s+/g, '');
            if (/^\\d{3}$/.test(compact)) return compact;
            const leadingThree = compact.match(/^(\\d{3})/);
            if (leadingThree) return leadingThree[1];
            const firstThree = compact.match(/\\d{3}/);
            if (firstThree) return firstThree[0];
            const first = compact.match(/\\d+/);
            return first ? first[0] : '';
          };
          const rows = Array.from(document.querySelectorAll('table tbody tr'));
          return rows.map((row) => {
            const cells = Array.from(row.querySelectorAll('td')).map(
              (td) => (td.textContent || '').replace(/\\s+/g, ' ').trim()
            );
            const yearMatch = (cells[0] || '').match(/^Year\\s*(\\d+)$/i);
            return {
              hasYear: !!yearMatch,
              yearNum: yearMatch ? Number(yearMatch[1]) : null,
              yearLabel: cells[0] || '',
              reading: cleanScore(cells[1] || ''),
              writing: cleanScore(cells[2] || ''),
              spelling: cleanScore(cells[3] || ''),
              grammar: cleanScore(cells[4] || ''),
              numeracy: cleanScore(cells[5] || '')
            };
          });
        }
        """
    )
    if not isinstance(table_rows, list):
        return []

    rows: list[dict[str, Any]] = []
    for entry in table_rows:
        if not isinstance(entry, dict):
            continue
        if not entry.get("hasYear"):
            continue
        year_level = int(entry.get("yearNum"))
        rows.append(
            {
                "ACARA School ID": school_id,
                "School Name": school_name,
                "Year": year_level,
                "Reading": entry.get("reading", ""),
                "Writing": entry.get("writing", ""),
                "Numeracy": entry.get("numeracy", ""),
                "Grammar": entry.get("grammar", ""),
                "Spelling": entry.get("spelling", ""),
            }
        )
    return rows


def extract_json_rows(
    page, school_id: str, school_name: str, year: int
) -> tuple[list[dict[str, Any]], bool]:
    payload = page.evaluate(
        """
        ({ schoolId }) => fetch(
          `https://myschool.edu.au/content/acara-myschool/au/en/school/naplan/results/jcr:content/root/container/globalconfig_1719137697.result_naplan.json?sml_id=${schoolId}`,
          { credentials: 'include', headers: { accept: 'application/json, text/plain, */*' } }
        ).then(async (res) => {
          const text = await res.text();
          let data = null;
          try { data = JSON.parse(text); } catch {}
          return {
            ok: res.ok,
            status: res.status,
            data,
            hasChallengeText: text.includes('Challenge Required') || text.includes('challengeType')
          };
        })
        """,
        {"schoolId": school_id},
    )
    if not isinstance(payload, dict) or not payload.get("ok"):
        return [], False
    if payload.get("hasChallengeText"):
        return [], False

    data = payload.get("data") or {}
    response = data.get("response") if isinstance(data, dict) else {}
    numbers = response.get("Numbers") if isinstance(response, dict) else []
    if not isinstance(numbers, list):
        return [], False

    years: dict[int, dict[str, Any]] = {}
    for result in numbers:
        if not isinstance(result, dict):
            continue
        if int(result.get("CAL_YR", 0) or 0) != year:
            continue
        year_level = int(result.get("YearLevel_ID", 0) or 0)
        if year_level not in (3, 5, 7, 9):
            continue
        domain = str(result.get("Domain_Desc", "")).replace("& Punctuation", "").strip()
        if "Grammar" in domain:
            domain = "Grammar"
        if domain not in DOMAINS:
            continue
        years.setdefault(year_level, {})[domain] = result.get("SchoolAvg")

    rows: list[dict[str, Any]] = []
    for year_level in sorted(years):
        scores = years[year_level]
        rows.append(
            {
                "ACARA School ID": school_id,
                "School Name": school_name,
                "Year": year_level,
                **{
                    domain: (
                        "-"
                        if scores.get(domain) is None
                        else str(scores.get(domain))
                    )
                    for domain in DOMAINS
                },
            }
        )
    return rows, True


def extract_school_rows(
    page, school_id: str, school_name: str, year: int, timeout_ms: int
) -> tuple[list[dict[str, Any]], bool]:
    url = f"https://myschool.edu.au/school/{school_id}/naplan/results/{year}#studentresult"
    response = page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
    if response is not None:
        status = response.status
        if status >= 500:
            raise ServerUnavailableError(f"My School returned HTTP {status}")
        if status in (403, 429):
            raise ExtractionError(f"My School returned HTTP {status} (blocked/challenge)")
    wait_for_school_results_ready(page, timeout_ms)

    try:
        page.get_by_role("heading", name="Student results").first.wait_for(
            timeout=min(timeout_ms, 8000)
        )
        page.locator("table tbody tr").first.wait_for(timeout=min(timeout_ms, 8000))
        rows = extract_table_rows(page, school_id, school_name, year)
        if rows:
            return rows, True
    except Exception:
        pass

    rows, verified = extract_json_rows(page, school_id, school_name, year)
    if verified:
        return rows, True
    raise ExtractionError(f"Unverified response for school {school_id} (challenge/invalid payload)")


def main() -> int:
    args = parse_args()
    schools = load_schools(args.schools_json)
    if args.max_schools is not None:
        schools = schools[: max(0, args.max_schools)]

    existing_ids = set() if args.no_resume else load_existing_ids(args.output)
    done_file = checkpoint_path(args.output)
    if args.no_resume:
        done_file.write_text("", encoding="utf-8")
    done_ids = set() if args.no_resume else load_done_ids(done_file)
    existing_ids.update(done_ids)

    append = not args.no_resume and args.output.exists()
    if args.no_resume or not append:
        write_rows(args.output, [], append=False)

    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        raise ExtractionError(
            "Playwright is required. Install with: pip install playwright "
            "&& playwright install chromium"
        ) from exc

    exported = 0
    skipped = 0
    failures = 0
    logged_errors = 0
    timeout_ms = int(args.timeout * 1000)

    with sync_playwright() as pw:
        browser = None
        if args.persistent_context:
            args.user_data_dir.mkdir(parents=True, exist_ok=True)
            context = pw.chromium.launch_persistent_context(
                str(args.user_data_dir.resolve()),
                headless=not args.headed,
                slow_mo=args.slow_mo_ms,
                args=["--disable-blink-features=AutomationControlled"],
            )
            page = context.pages[0] if context.pages else context.new_page()
        else:
            browser = pw.chromium.launch(
                headless=not args.headed,
                slow_mo=args.slow_mo_ms,
                args=["--disable-blink-features=AutomationControlled"],
            )
            context = browser.new_context()
            page = context.new_page()
        page.set_default_timeout(timeout_ms)
        try:
            page.goto("https://myschool.edu.au/", wait_until="domcontentloaded", timeout=timeout_ms)
            wait_for_school_results_ready(page, min(timeout_ms, 12000))
        except Exception:
            pass

        for idx, school in enumerate(schools, start=1):
            school_id = school["id"]
            school_name = school["name"]
            if school_id in existing_ids:
                skipped += 1
                continue
            try:
                rows: list[dict[str, Any]] = []
                verified = False
                logged_error = False
                last_error: Exception | None = None
                for attempt in range(args.retry_count):
                    try:
                        rows, verified = extract_school_rows(
                            page, school_id=school_id, school_name=school_name,
                            year=args.year, timeout_ms=timeout_ms
                        )
                        if verified:
                            break
                    except (ExtractionError, PlaywrightTimeoutError, PlaywrightError) as exc:
                        last_error = exc
                        if isinstance(exc, ServerUnavailableError):
                            logged_error = True
                            logged_errors += 1
                            print(
                                f"[{idx}/{len(schools)}] {school_name or school_id}: "
                                f"server 500; logged and continuing",
                                file=sys.stderr,
                            )
                            log_school_error(
                                args.output,
                                school_id,
                                school_name,
                                "HTTP 500 / internal server error",
                                f"https://myschool.edu.au/school/{school_id}/naplan/results/{args.year}#studentresult",
                            )
                            break
                        if (
                            isinstance(exc, PlaywrightError)
                            and "Target page, context or browser has been closed" in str(exc)
                        ):
                            logged_error = True
                            logged_errors += 1
                            log_school_error(
                                args.output,
                                school_id,
                                school_name,
                                "Target page/context/browser closed",
                                f"https://myschool.edu.au/school/{school_id}/naplan/results/{args.year}#studentresult",
                            )
                            print(
                                f"[{idx}/{len(schools)}] {school_name or school_id}: "
                                f"browser closed; logged and continuing",
                                file=sys.stderr,
                            )
                            try:
                                page = context.new_page()
                                page.set_default_timeout(timeout_ms)
                            except Exception:
                                if args.persistent_context:
                                    context = pw.chromium.launch_persistent_context(
                                        str(args.user_data_dir.resolve()),
                                        headless=not args.headed,
                                        slow_mo=args.slow_mo_ms,
                                        args=["--disable-blink-features=AutomationControlled"],
                                    )
                                    page = context.pages[0] if context.pages else context.new_page()
                                else:
                                    if browser is None or not browser.is_connected():
                                        browser = pw.chromium.launch(
                                            headless=not args.headed,
                                            slow_mo=args.slow_mo_ms,
                                            args=["--disable-blink-features=AutomationControlled"],
                                        )
                                    context = browser.new_context()
                                    page = context.new_page()
                                page.set_default_timeout(timeout_ms)
                            break
                        if attempt + 1 < args.retry_count:
                            time.sleep(args.retry_delay)
                if logged_error:
                    continue
                if not verified:
                    if last_error:
                        raise last_error
                    raise ExtractionError(f"Could not verify school {school_id}")
                if rows:
                    write_rows(args.output, rows, append=True)
                save_done_id(done_file, school_id)
                existing_ids.add(school_id)
                exported += len(rows)
                print(
                    f"[{idx}/{len(schools)}] {school_name or school_id}: "
                    f"{len(rows)} year rows",
                    file=sys.stderr,
                )
            except (ExtractionError, PlaywrightTimeoutError, PlaywrightError) as exc:
                failures += 1
                print(
                    f"[{idx}/{len(schools)}] {school_name or school_id}: failed ({exc})",
                    file=sys.stderr,
                )
            if args.delay > 0:
                time.sleep(args.delay)

        context.close()
        if browser is not None:
            browser.close()

    print(
        f"Wrote {exported} rows to {args.output}; skipped {skipped} schools; "
        f"failed {failures} schools; logged {logged_errors} server/browser errors "
        f"in {args.output.with_suffix(args.output.suffix + '.server_errors.csv')}."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ExtractionError, OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1)
