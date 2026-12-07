import os
import json
import uuid
import asyncio
import httpx
import sqlite3
import hashlib
import time
import html as html_lib
import trafilatura
from bs4 import BeautifulSoup
from datetime import datetime
from urllib.parse import urlparse
from models import Configuration
from fastapi import FastAPI, HTTPException
from dotenv import load_dotenv
from fastapi.responses import FileResponse
from LLM.llm_pipeline import process_job
from SCORING.scoring_engine import calculate_opportunity_score
from fastapi import Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from database import get_db
from database import Base, engine, create_tables
from sqlalchemy import select
from schemas import ConfigurationCreate
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse
# --------------------------------------------------
# LOAD ENVIRONMENT VARIABLES
# --------------------------------------------------

try:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    load_dotenv(os.path.join(BASE_DIR, ".env"))
    templates = Jinja2Templates(
    directory=os.path.join(BASE_DIR, "templates")
)

    app = FastAPI()
    
    SERPAPI_KEY = os.getenv("SERPAPI_KEY")

    ORIGINAL_FILE = os.path.join(BASE_DIR, "serpapi_response.json")
    EXTRACTED_FILE = os.path.join(BASE_DIR, "extracted_jobs.json")
    DATABASE_FILE = os.path.join(BASE_DIR, "staffing_aiop.db")

except Exception as error:
    raise RuntimeError(
        f"Application initialization failed: {str(error)}"
    )


# --------------------------------------------------
# SETTINGS FOR SCRAPE-vs-DESCRIPTION DECISION
# --------------------------------------------------

MIN_DESCRIPTION_CHARS = 800
MAX_LLM_CHARS = 12000
MIN_JSONLD_CHARS = 200
MIN_TRAFILATURA_CHARS = 300

BLOCKED_PAGE_MARKERS = (
    "sign in to",
    "join now",
    "log in to continue",
    "enable javascript",
    "captcha",
    "access denied",
)


def is_description_sufficient(description):
    return len((description or "").strip()) >= MIN_DESCRIPTION_CHARS


def looks_like_blocked_page(text):
    lowered = (text or "").lower()

    return len(text or "") < 1500 and any(
        marker in lowered for marker in BLOCKED_PAGE_MARKERS
    )


def trim_for_llm(text):
    """Collapse whitespace and cap the length. No keyword trimming."""

    text = " ".join((text or "").split())

    return text[:MAX_LLM_CHARS]


# --------------------------------------------------
# DATABASE INITIALIZATION
# --------------------------------------------------

def initialize_database():

    conn = sqlite3.connect(DATABASE_FILE)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS hiring_signals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_title TEXT,
            company_name TEXT,
            location TEXT,
            source TEXT,
            source_url TEXT,
            description TEXT,
            scraped_text TEXT,
            hash_value TEXT,
            skills_json TEXT,
            experience TEXT,
            salary TEXT,
            employment_type TEXT,
            posted_time TEXT,
            collected_at TEXT,
            scraped_at TEXT,
            scrape_status TEXT DEFAULT 'Pending',
            pipeline_status TEXT DEFAULT 'Pending',
            total_openings INTEGER,
            required_education TEXT,
            min_experience_years REAL,
            industry TEXT,
            salary_min_lpa REAL,
            salary_max_lpa REAL,
            technology_fit_score REAL,
            education_score REAL,
            experience_score REAL,
            salary_fit_score REAL,
            overall_score REAL,
            score_details TEXT,
            score_summary TEXT,
            scored_at TEXT
        )
    """)

    cursor.execute("PRAGMA table_info(hiring_signals)")
    columns = {row[1] for row in cursor.fetchall()}

    # Rename the old hash column
    if "content_hash" in columns and "hash_value" not in columns:

        cursor.execute("""
            ALTER TABLE hiring_signals
            RENAME COLUMN content_hash TO hash_value
        """)

        columns.remove("content_hash")
        columns.add("hash_value")

    # If both columns exist, copy old values into the new column
    elif "content_hash" in columns and "hash_value" in columns:

        cursor.execute("""
            UPDATE hiring_signals
            SET hash_value = content_hash
            WHERE hash_value IS NULL OR hash_value = ''
        """)

        cursor.execute("""
            ALTER TABLE hiring_signals
            DROP COLUMN content_hash
        """)

        columns.remove("content_hash")

    # Add any required columns missing from an older database
    required_columns = {
        "source_url": "TEXT",
        "description": "TEXT",
        "scraped_text": "TEXT",
        "hash_value": "TEXT",
        "skills_json": "TEXT",
        "experience": "TEXT",
        "salary": "TEXT",
        "employment_type": "TEXT",
        "posted_time": "TEXT",
        "collected_at": "TEXT",
        "scraped_at": "TEXT",
        "scrape_status": "TEXT DEFAULT 'Pending'",
        "pipeline_status": "TEXT DEFAULT 'Pending'",
        "selected_data_source": "TEXT",
        "total_openings": "INTEGER",
        "required_education": "TEXT",
        "min_experience_years": "REAL",
        "industry": "TEXT",
        "salary_min_lpa": "REAL",
        "salary_max_lpa": "REAL",
        "technology_fit_score": "REAL",
        "education_score": "REAL",
        "experience_score": "REAL",
        "salary_fit_score": "REAL",
        "overall_score": "REAL",
        "score_details": "TEXT",
        "score_summary": "TEXT",
        "scored_at": "TEXT"
    }

    for column_name, column_type in required_columns.items():

        if column_name not in columns:

            cursor.execute(
                f"ALTER TABLE hiring_signals "
                f"ADD COLUMN {column_name} {column_type}"
            )

            print(f"Added database column: {column_name}")

    # Remove unwanted database columns
    unwanted_columns = [
        "attempts",
        "error",
        "need_review",
        "scrape_error",
        "pipeline_error",
        "posted_date",
        "bench_match_score"
    ]

    cursor.execute("PRAGMA table_info(hiring_signals)")
    columns = {row[1] for row in cursor.fetchall()}

    for column_name in unwanted_columns:

        if column_name in columns:

            cursor.execute(
                f"ALTER TABLE hiring_signals "
                f"DROP COLUMN {column_name}"
            )

            print(f"Removed database column: {column_name}")

    # Ensure hash_value is unique
    cursor.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS
        idx_hiring_signals_hash_value
        ON hiring_signals(hash_value)
    """)

    cursor.execute("PRAGMA table_info(hiring_signals)")

    print("\nFINAL DATABASE COLUMNS:")

    for column in cursor.fetchall():
        print(column[1])

    print("\nDATABASE PATH:", DATABASE_FILE)

    conn.commit()
    conn.close()


# --------------------------------------------------
# EXTRACT INDIVIDUAL JOB RECORDS
# --------------------------------------------------

def extract_job_records(data):

    try:

        jobs = data.get("jobs_results", [])

        extracted_jobs = []

        for job in jobs:

            try:

                extensions = job.get("extensions", [])

                job_record = {

                    "job_title": job.get("title") or job.get("job_title"),

                    "company_name": job.get("company_name"),

                    "location": job.get("location"),

                    "source": job.get("via"),

                    "source_url": resolve_source_url(job),

                    "description": job.get("description"),

                    "employment_type": None,

                    "salary": job.get("salary"),

                    "posted_time": None,

                    "collected_at": datetime.now().isoformat()

                }

                # Extract employment type and posting time
                for item in extensions:

                    normalized_item = (
                        item.lower()
                        .replace("–", "-")
                        .replace("—", "-")
                        .strip()
                    )

                    if normalized_item in [
                        "full-time",
                        "part-time",
                        "contract",
                        "temporary",
                        "internship"
                    ]:

                        job_record["employment_type"] = item

                    if "ago" in item.lower():

                        job_record["posted_time"] = item

                extracted_jobs.append(job_record)

            except Exception as error:

                print(
                    f"Individual job extraction failed: {str(error)}"
                )

                continue

        return extracted_jobs

    except Exception as error:

        raise RuntimeError(
            f"Job extraction failed: {str(error)}"
        )


# --------------------------------------------------
# DUPLICATE DETECTION
# --------------------------------------------------

def resolve_source_url(job):

    source_url = (
        job.get("source_link")
        or job.get("share_link")
        or job.get("link")
        or job.get("source_url")
    )

    if not source_url:

        apply_options = job.get("apply_options") or []

        if apply_options and isinstance(apply_options[0], dict):

            source_url = apply_options[0].get("link")

    return source_url


def compute_hash(job):

    source_url = (
        job.get("source_url")
        or resolve_source_url(job)
        or ""
    )

    # Prefer source URL when available
    if source_url:

        hash_source = source_url

    else:

        # Use company, job title and location as fallback
        hash_source = (
            str(job.get("company_name") or "")
            + str(job.get("job_title") or job.get("title") or "")
            + str(job.get("location") or "")
        )

        # Generate UUID only when all identifying details are missing
        if not hash_source:
            hash_source = str(uuid.uuid4())

    return hashlib.sha256(
        hash_source.encode("utf-8")
    ).hexdigest()


def get_existing_hashes():

    conn = sqlite3.connect(DATABASE_FILE)

    try:

        cursor = conn.cursor()

        cursor.execute("""
            SELECT hash_value
            FROM hiring_signals
            WHERE hash_value IS NOT NULL
              AND hash_value != ''
        """)

        existing_hashes = {
            row[0]
            for row in cursor.fetchall()
        }

        return existing_hashes

    finally:

        conn.close()


# --------------------------------------------------
# SAVE EXTRACTED JOBS INTO SQLITE
# --------------------------------------------------

def save_jobs_to_database(jobs):

    conn = sqlite3.connect(DATABASE_FILE)
    cursor = conn.cursor()

    saved_count = 0
    duplicate_count = 0

    try:

        for job in jobs:

            source_url = job.get("source_url") or ""

            hash_value = job.get("hash_value") or compute_hash(job)

            try:

                cursor.execute("""
                    INSERT INTO hiring_signals (
                        job_title,
                        company_name,
                        location,
                        source,
                        source_url,
                        description,
                        scraped_text,
                        hash_value,
                        skills_json,
                        experience,
                        salary,
                        employment_type,
                        posted_time,
                        collected_at,
                        scraped_at,
                        scrape_status,
                        pipeline_status,
                        selected_data_source,
                        total_openings,
                        required_education,
                        min_experience_years,
                        industry,
                        salary_min_lpa,
                        salary_max_lpa,
                        technology_fit_score,
                        education_score,
                        experience_score,
                        salary_fit_score,
                        overall_score,
                        score_details,
                        score_summary,
                        scored_at
                    )
                    VALUES (
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                        ?, ?
                    )
                """, (
                    job.get("job_title"),
                    job.get("company_name"),
                    job.get("location"),
                    job.get("source"),
                    source_url or None,
                    job.get("description"),
                    job.get("scraped_text"),
                    hash_value,
                    json.dumps(job.get("skills") or []),
                    job.get("experience"),
                    job.get("salary"),
                    job.get("employment_type"),
                    job.get("posted_time"),
                    job.get("collected_at"),
                    job.get("scraped_at"),
                    job.get("scrape_status", "Pending"),
                    job.get("pipeline_status", "Pending"),
                    job.get("selected_data_source"),

                    # Extracted fields
                    job.get("total_openings"),
                    job.get("required_education"),
                    job.get("min_experience_years"),
                    job.get("industry"),

                    # Salary fields
                    job.get("salary_min_lpa"),
                    job.get("salary_max_lpa"),

                    # Four scoring factors
                    job.get("technology_fit_score"),
                    job.get("education_score"),
                    job.get("experience_score"),
                    job.get("salary_fit_score"),

                    # Overall scoring
                    job.get("overall_score"),
                    job.get("score_details"),
                    job.get("score_summary"),
                    job.get("scored_at")
                ))

                saved_count += 1

            except sqlite3.IntegrityError:

                duplicate_count += 1

        conn.commit()

    except Exception:

        conn.rollback()
        raise

    finally:

        conn.close()

    return {
        "saved": saved_count,
        "duplicates": duplicate_count
    }

# --------------------------------------------------
# SCRAPE CONTENT FROM A SINGLE URL
# --------------------------------------------------

def extract_jobposting_text(soup):
    """Read the JobPosting JSON-LD description. Must run before <script> tags are removed."""

    for tag in soup.find_all("script", type="application/ld+json"):

        try:
            data = json.loads(tag.string or "")
        except ValueError:
            continue

        if isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            items = data.get("@graph") or [data]
        else:
            continue

        for item in items:

            if not isinstance(item, dict):
                continue

            item_type = item.get("@type")

            if item_type == "JobPosting" or (
                isinstance(item_type, list) and "JobPosting" in item_type
            ):

                raw = item.get("description") or ""

                # Unescape first, so escaped tags like &lt;br&gt; become real tags
                # and are then stripped.
                return BeautifulSoup(
                    html_lib.unescape(raw),
                    "html.parser"
                ).get_text(" ", strip=True)

    return None


async def scrape_url(url, client):

    try:
        parsed_url = urlparse(url)

        if parsed_url.scheme not in ["http", "https"]:
            raise ValueError("Invalid URL scheme")

        if not parsed_url.netloc:
            raise ValueError("Invalid URL")

        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )
        }

        response = await client.get(
            url,
            headers=headers,
            timeout=8
        )

        response.raise_for_status()

        soup = BeautifulSoup(response.content, "html.parser")

        # 1. JSON-LD
        jsonld_text = extract_jobposting_text(soup)

        clean_text = None
        clean_source = None

        if jsonld_text and len(jsonld_text) >= MIN_JSONLD_CHARS:
            clean_text = jsonld_text
            clean_source = "JSON-LD"

        else:
            # 2. Trafilatura
            trafilatura_text = await asyncio.to_thread(
                trafilatura.extract,
                response.content,
                favor_precision=True,
                include_tables=True,
                include_comments=False
            )

            if (
                trafilatura_text
                and len(trafilatura_text) >= MIN_TRAFILATURA_CHARS
            ):
                clean_text = trafilatura_text
                clean_source = "Trafilatura"

        return {
            "clean_text": clean_text,
            "clean_source": clean_source
        }

    except httpx.TimeoutException as error:
        raise RuntimeError(f"Website request timed out: {str(error)}")

    except httpx.HTTPError as error:
        raise RuntimeError(f"Website request failed: {str(error)}")

    except ValueError as error:
        raise RuntimeError(
            f"URL validation or content error: {str(error)}"
        )

    except Exception as error:
        raise RuntimeError(f"Scraping failed: {str(error)}")

    
def get_scrape_urls(job, limit=3):

    candidates = [
    job.get("source_link"),
    job.get("source_url")
]

    for option in job.get("apply_options") or []:
        if isinstance(option, dict):
            candidates.append(option.get("link"))

    candidates += [job.get("link"), job.get("share_link")]

    urls, seen = [], set()

    for url in candidates:
        if url and url not in seen:
            seen.add(url)
            urls.append(url)

    return urls[:limit]


async def scrape_with_fallback(urls, client, scrape_semaphore):

    errors = []

    for url in urls:

        try:
            start = time.perf_counter()

            async with scrape_semaphore:
                result = await scrape_url(url, client)

            elapsed = time.perf_counter() - start

            if not result["clean_text"]:
                raise RuntimeError(
                    "No usable job content "
                    "(no JSON-LD or Trafilatura text)"
                )

            if looks_like_blocked_page(result["clean_text"]):
                raise RuntimeError(
                    "Page looks like a login or blocked page"
                )

            print(
                f"Scraped {url} via {result['clean_source']} "
                f"in {elapsed:.2f}s after {len(errors)} failed attempt(s)"
            )

            return result, url, errors

        except Exception as error:
            errors.append(f"{url}: {error}")
            print(f"Scrape attempt failed: {url}: {error}")

    return None, None, errors

# --------------------------------------------------
# 6. PROCESS A SINGLE JOB (CONDITIONAL SCRAPE + GEMINI)
# --------------------------------------------------

async def process_single_job(
    original_job,
    client,
    scrape_semaphore,
    gemini_semaphore
):

    collected_at = datetime.now().isoformat()

    source_url = resolve_source_url(original_job)

    base_record = {

        "job_title": (
            original_job.get("title")
            or original_job.get("job_title")
        ),

        "company_name": original_job.get("company_name"),

        "location": original_job.get("location"),

        "source": original_job.get("via"),

        "source_url": source_url,

        "hash_value": original_job.get("hash_value"),

        "description": original_job.get("description"),

        "collected_at": collected_at,

        "scraped_at": None,

        "scraped_text": None,

        "skills": [],

        "experience": None,

        "salary": original_job.get("salary"),

        "employment_type": None,

        "posted_time": (
            original_job.get("detected_extensions") or {}
        ).get("posted_at"),

        "scrape_status": "Pending",

        "scrape_error": None,

        "pipeline_status": "Pending",

        "pipeline_error": None,

        "selected_data_source": None

    }

    description = (
        original_job.get("description") or ""
    ).strip()

    description_is_limited = not is_description_sufficient(
        description
    )

    scraped_text = None

    # --------------------------------------------------
    # 1. CONDITIONAL SCRAPING
    # --------------------------------------------------

    if description_is_limited:

        scrape_urls = get_scrape_urls(original_job)
        #set as default
        selected_data_source = "SerpAPI"

        if scrape_urls:

            scrape_result, used_url, errors = await scrape_with_fallback(
                scrape_urls,
                client,
                scrape_semaphore
                )

            if scrape_result:

                scraped_text = scrape_result["clean_text"]

                base_record["scraped_text"] = scrape_result["clean_text"]

                base_record["scraped_at"] = datetime.now().isoformat()

                base_record["scrape_status"] = "Success"

                selected_data_source = "Scraping"

            else:

                base_record["scrape_status"] = "Failed"

                base_record["scrape_error"] = " | ".join(errors)

        else:

            base_record["scrape_status"] = "Failed"

            base_record["scrape_error"] = (
                "Job webpage URL is unavailable"
            )

        # Use the clean scraped text when available,
        # otherwise fall back to the SerpAPI description.

        if scraped_text:

            llm_text = trim_for_llm(scraped_text)

        else:

            llm_text = trim_for_llm(description)

    else:

        # Description is already sufficient. No scraping needed.

        base_record["scrape_status"] = "Skipped"

        llm_text = trim_for_llm(description)

        selected_data_source = "SerpAPI"

    base_record["selected_data_source"] = selected_data_source

    # --------------------------------------------------
    # 2. CHECK AVAILABLE DESCRIPTION
    # --------------------------------------------------

    if not llm_text:

        message = (
            base_record["scrape_error"]
            or "No job description available"
        )

        base_record["pipeline_status"] = "Failed"

        base_record["pipeline_error"] = message

        return {
            "success": False,
            "record": base_record,
            "error": message
        }

    # --------------------------------------------------
    # 3. SEND DESCRIPTION TO GEMINI
    # --------------------------------------------------

    gemini_input = original_job.copy()

    gemini_input["description"] = llm_text

    try:

        async with gemini_semaphore:
            result = await process_job(gemini_input)

    except Exception as error:

        error_message = str(error)

        base_record["pipeline_status"] = "Failed"

        base_record["pipeline_error"] = error_message

        return {
            "success": False,
            "record": base_record,
            "error": f"Gemini processing failed: {error_message}"
        }

    # --------------------------------------------------
    # 4. CHECK EXTRACTION AND VALIDATION RESULT
    # --------------------------------------------------

    if not result or not result.get("success"):

        error_details = (

            result.get("errors")
            or result.get("message")
            or "Gemini extraction or validation failed"

        ) if result else "Gemini returned an empty result"

        error_message = (

            error_details
            if isinstance(error_details, str)
            else json.dumps(error_details, ensure_ascii=False)

        )

        base_record["pipeline_status"] = "Failed"

        base_record["pipeline_error"] = error_message

        return {
            "success": False,
            "record": base_record,
            "error": error_message
        }

    # --------------------------------------------------
    # 5. PREPARE FINAL STRUCTURED JOB RECORD
    # --------------------------------------------------

    
    extracted_data = result.get("data") or {}
    if not isinstance(extracted_data, dict):
        raise TypeError(
            f"Gemini extracted_data must be a dictionary, "
            f"but received {type(extracted_data).__name__}: {extracted_data}"
    )
    final_job = {
        **base_record,

        "job_title": extracted_data.get("job_title"),
        "company_name": extracted_data.get("company_name"),
        "location": extracted_data.get("location"),
        "skills": extracted_data.get("skills") or [],
        "experience": extracted_data.get("experience"),
        "salary": extracted_data.get("salary"),

        # Salary values for scoring
        "salary_min_lpa": extracted_data.get("salary_min_lpa"),
        "salary_max_lpa": extracted_data.get("salary_max_lpa"),

        "employment_type": extracted_data.get("employment_type"),

        # Extracted requirements
        "total_openings": extracted_data.get("total_openings"),
        "required_education": extracted_data.get("required_education"),
        "min_experience_years": extracted_data.get("min_experience_years"),
        "industry": extracted_data.get("industry"),

        "pipeline_status": "Success",
        "pipeline_error": None,
        "warnings": result.get("warnings", [])
    }

    # Prepare job data for the scoring engine
    scoring_input = {
        "required_skills": final_job["skills"],
        "required_education": final_job["required_education"],
        "min_experience_years": final_job["min_experience_years"],
        "salary_min_lpa": final_job["salary_min_lpa"],
        "salary_max_lpa": final_job["salary_max_lpa"]
    }

    # Calculate opportunity score
    scoring_result = await calculate_opportunity_score(scoring_input)
    print("\n--- SCORING DEBUG ---")
    print("Extracted data type:", type(extracted_data))
    print("Final job type:", type(final_job))
    print("Scoring input type:", type(scoring_input))
    print("Scoring input:", scoring_input)
    print("---------------------\n")
    # Attach individual factor scores and overall score
    final_job.update({
    "technology_fit_score": scoring_result["factor_scores"]["technology_fit"],
    "education_score": scoring_result["factor_scores"]["education"],
    "experience_score": scoring_result["factor_scores"]["experience"],
    "salary_fit_score": scoring_result["factor_scores"]["salary_fit"],
    "overall_score": scoring_result["overall_score"],
    "score_details": json.dumps(scoring_result, ensure_ascii=False),
    "score_summary": scoring_result["score_summary"],
    "scored_at": datetime.now().isoformat()
})

    return {
        "success": True,
        "record": final_job,
        "error": None
    }


# --------------------------------------------------
# SERPAPI SEARCH ENDPOINT
# --------------------------------------------------


@app.post("/search/{configuration_id}")
async def search_jobs(
    configuration_id: int,
    db: AsyncSession = Depends(get_db)
):
    start_time = time.time()

    # STEP 1: Fetch saved configuration
    configuration = await db.get(
        Configuration,
        configuration_id
    )

    if configuration is None:
        raise HTTPException(
            status_code=404,
            detail="Configuration not found"
        )

    # STEP 2: Build SerpAPI parameters
    config = {
        "engine": "google_jobs",
        "q": configuration.q,
        "location": configuration.location,
        "hl": configuration.hl,
        "gl": configuration.gl
    }

    if not SERPAPI_KEY:
        raise HTTPException(
            status_code=500,
            detail="SERPAPI_KEY is missing"
        )

    params = config.copy()
    params["api_key"] = SERPAPI_KEY

    # STEP 3: Create HTTP client
    async with httpx.AsyncClient(timeout=60.0) as client:

        # STEP 4: SerpAPI request (First page only)
        serpapi_start = time.perf_counter()

        try:
            response = await client.get(
                "https://serpapi.com/search.json",
                params=params
            )

            response.raise_for_status()

            serpapi_data = response.json()

            print("\n========== SERPAPI DEBUG ==========")
            print("HTTP status:", response.status_code)
            print("Response URL:", response.url)
            print("Search parameters:", serpapi_data.get("search_parameters"))
            print("Search information:", serpapi_data.get("search_information"))
            print("API error:", serpapi_data.get("error"))

            jobs = serpapi_data.get("jobs_results", [])

            print("Jobs received:", len(jobs))
            print("===================================\n")

        except httpx.HTTPError as error:
            raise HTTPException(
                status_code=502,
                detail=f"SerpAPI request failed: {str(error)}"
            )

        except ValueError as error:
            raise HTTPException(
                status_code=502,
                detail=f"Invalid SerpAPI JSON response: {str(error)}"
            )

        finally:
            serpapi_time = round(
                time.perf_counter() - serpapi_start, 2
            )
            print(f"SerpAPI time: {serpapi_time} seconds")

        # STEP 5: Save original response
        with open(ORIGINAL_FILE, "w", encoding="utf-8") as file:
            json.dump(
                serpapi_data,
                file,
                indent=4,
                ensure_ascii=False
            )

        print("\n========== SERPAPI DEBUG ==========")
        print("Total jobs returned:", len(jobs))
        print("Search query:", config["q"])
        print("Search location:", config["location"])
        print("===================================\n")

        final_jobs = []
        database_records = []
        failed_jobs = []

        # STEP 6: Duplicate detection
        existing_hashes = await asyncio.to_thread(
            get_existing_hashes
        )

        unique_jobs = []
        seen_hashes = set()
        duplicates_skipped = 0

        for job in jobs:
            job = job.copy()
            hash_value = compute_hash(job)

            if (
                hash_value in existing_hashes
                or hash_value in seen_hashes
            ):
                duplicates_skipped += 1
                continue

            job["hash_value"] = hash_value
            seen_hashes.add(hash_value)
            unique_jobs.append(job)

        print("Jobs received:", len(jobs))
        print("Duplicates skipped:", duplicates_skipped)
        print("Unique jobs to process:", len(unique_jobs))

        # STEP 7: Create concurrency limits
        scrape_semaphore = asyncio.Semaphore(5)
        gemini_semaphore = asyncio.Semaphore(3)

        # STEP 8: Process jobs concurrently
        processing_start = time.time()

        tasks = [
            process_single_job(
                job,
                client,
                scrape_semaphore,
                gemini_semaphore
            )
            for job in unique_jobs
        ]

        results = await asyncio.gather(
            *tasks,
            return_exceptions=True
        )

        # STEP 9: Collect results
        for original_job, result in zip(unique_jobs, results):

            if isinstance(result, Exception):

                error_message = str(result)

                failed_record = {
                    "job_title": (
                        original_job.get("title")
                        or original_job.get("job_title")
                    ),
                    "company_name": original_job.get("company_name"),
                    "location": original_job.get("location"),
                    "source": original_job.get("via"),
                    "source_url": resolve_source_url(original_job),
                    "hash_value": original_job.get("hash_value"),
                    "selected_data_source": "Not Determined",
                    "collected_at": datetime.now().isoformat(),
                    "scrape_status": "Failed",
                    "pipeline_status": "Failed",
                    "skills": []
                }

                database_records.append(failed_record)

                failed_jobs.append({
                    "job_title": failed_record["job_title"],
                    "company_name": failed_record["company_name"],
                    "error": error_message
                })

                continue

            record = result["record"]
            database_records.append(record)

            if result["success"]:
                final_jobs.append(record)

            else:
                failed_jobs.append({
                    "job_title": record.get("job_title"),
                    "company_name": record.get("company_name"),
                    "source_url": record.get("source_url"),
                    "error": result["error"]
                })

        processing_time = round(
            time.time() - processing_start, 2
        )

        print(f"Job processing time: {processing_time} seconds")

    # HTTP client closes here after all processing is completed.

    # STEP 10: Save processed jobs into SQLite
    database_result = await asyncio.to_thread(
        save_jobs_to_database,
        database_records
    )

    print(f"Database save result: {database_result}")

    # STEP 11: Save successful extracted jobs into JSON

    # Add configuration ID to every extracted job
    for job in final_jobs:
        job["configuration_id"] = configuration_id

    # Create a separate file for this configuration
    configuration_file = os.path.join(
        BASE_DIR,
        f"extracted_jobs_config_{configuration_id}.json"
    )
    # Save all extracted jobs
    with open(configuration_file, "w", encoding="utf-8") as file:

        json.dump(
        final_jobs,
        file,
        indent=4,
        ensure_ascii=False
    )
    print("Extracted jobs saved:", configuration_file)
    # STEP 12: Calculate total processing time
    total_time = round(time.time() - start_time, 2)

    # STEP 13: Return final response
    return {
        "message": "Job processing completed",
        "total_jobs_received": len(jobs),
        "unique_jobs_processed": len(unique_jobs),
        "duplicates_skipped": duplicates_skipped,
        "successful_jobs": len(final_jobs),
        "failed_jobs": len(failed_jobs),
        "database_saved": database_result["saved"],
        "database_duplicates": database_result["duplicates"],
        "serpapi_time_seconds": serpapi_time,
        "processing_time_seconds": processing_time,
        "total_time_seconds": total_time,
        "failed_job_details": failed_jobs,
        "jobs": final_jobs
    }

# --------------------------------------------------
# RETRIEVE ALL STORED HIRING SIGNALS
# --------------------------------------------------

@app.get("/jobs")
def get_all_jobs():

    connection = None

    try:

        connection = sqlite3.connect(
            DATABASE_FILE,
            timeout=30
        )

        connection.execute("PRAGMA busy_timeout = 30000")

        connection.row_factory = sqlite3.Row

        cursor = connection.cursor()

        cursor.execute("""
            SELECT *
            FROM hiring_signals
            ORDER BY id DESC
        """)

        rows = cursor.fetchall()

        jobs = [
            dict(row)
            for row in rows
        ]

        return {

            "total_jobs": len(jobs),

            "jobs": jobs

        }

    except sqlite3.Error as error:

        raise HTTPException(
            status_code=500,
            detail=f"Database operation failed: {str(error)}"
        )

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=f"Retrieving jobs failed: {str(error)}"
        )

    finally:

        if connection:
            connection.close()


@app.post("/configurations")
async def create_configuration(
    configuration: ConfigurationCreate,
    db: AsyncSession = Depends(get_db)
):
    try:
        new_configuration = Configuration(
            configuration_name=configuration.configuration_name,
            q=configuration.q,
            location=configuration.location,
            hl=configuration.hl,
            gl=configuration.gl
        )

        db.add(new_configuration)

        await db.commit()

        await db.refresh(new_configuration)

        return {
            "message": "Configuration created successfully",
            "configuration": {
                "id": new_configuration.id,
                "configuration_name": new_configuration.configuration_name,
                "q": new_configuration.q,
                "location": new_configuration.location,
                "hl": new_configuration.hl,
                "gl": new_configuration.gl,
                "created_at": new_configuration.created_at
            }
        }

    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Error creating configuration: {str(e)}"
        )

@app.get("/configurations")
async def get_configurations(
    db: AsyncSession = Depends(get_db)
):
    try:
        result = await db.execute(
            select(Configuration).order_by(Configuration.id)
        )
    
        configurations = result.scalars().all()

        return configurations

    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Error fetching configurations: {str(e)}"
        )

    
@app.get("/configurations/{configuration_id}")
async def get_configuration(
    configuration_id: int,
    db: AsyncSession = Depends(get_db)
):
    try:
        configuration = await db.get(
            Configuration,
            configuration_id
        )

        if configuration is None:
            raise HTTPException(
                status_code=404,
                detail="Configuration not found"
            )

        return configuration

    except HTTPException:
        raise

    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Error fetching configuration: {str(e)}"
        )

@app.put("/configurations/{configuration_id}")
async def update_configuration(
    configuration_id: int,
    configuration_data: ConfigurationCreate,
    db: AsyncSession = Depends(get_db)
):
    try:
        # Find the configuration
        configuration = await db.get(
            Configuration,
            configuration_id
        )

        # Check whether it exists
        if configuration is None:
            raise HTTPException(
                status_code=404,
                detail="Configuration not found"
            )

        # Update the existing values
        configuration.configuration_name = configuration_data.configuration_name
        configuration.q = configuration_data.q
        configuration.location = configuration_data.location
        configuration.hl = configuration_data.hl
        configuration.gl = configuration_data.gl

        # Save changes
        await db.commit()

        await db.refresh(configuration)

        return {
            "message": "Configuration updated successfully",
            "configuration": configuration
        }

    except HTTPException:
        raise

    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Error updating configuration: {str(e)}"
        )

@app.delete("/configurations/{configuration_id}")
async def delete_configuration(
    configuration_id: int,
    db: AsyncSession = Depends(get_db)
):
    try:
        # Find the configuration
        configuration = await db.get(
            Configuration,
            configuration_id
        )

        # Check whether it exists
        if configuration is None:
            raise HTTPException(
                status_code=404,
                detail="Configuration not found"
            )

        # Delete the configuration
        await db.delete(configuration)

        # Save changes
        await db.commit()

        return {
            "message": "Configuration deleted successfully",
            "deleted_id": configuration_id
        }

    except HTTPException:
        raise

    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Error deleting configuration: {str(e)}"
        )
@app.get("/health_checkup")
async def health():
    await create_tables()
    return "code successful"


@app.get(
    "/download/extracted/{configuration_id}",
    response_class=HTMLResponse
)
async def download_extracted(
    configuration_id: int,
    db: AsyncSession = Depends(get_db)
):
    try:
        configuration = await db.get(Configuration, configuration_id)

        if configuration is None:
            raise HTTPException(
                status_code=404,
                detail="Configuration not found."
            )

        configuration_file = os.path.join(
            BASE_DIR,
            f"extracted_jobs_config_{configuration_id}.json"
        )

        if not os.path.exists(configuration_file):
            raise HTTPException(
                status_code=404,
                detail="No extracted jobs file found. Run a search first."
            )

        with open(configuration_file, "r", encoding="utf-8") as file:
            jobs = json.load(file)

        if not jobs:
            raise HTTPException(
                status_code=404,
                detail="No extracted jobs available for this configuration."
            )

        html_content = templates.get_template(
            "extracted_jobs.html"
        ).render(
            jobs=jobs,
            configuration_id=configuration_id
        )

        return HTMLResponse(
    content=html_content,
    headers={
        "Content-Disposition": f'attachment; filename="extracted_jobs_config_{configuration_id}.html"'
    }
)

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"HTML response failed: {str(error)}"
        )

    

# --------------------------------------------------
# INITIALIZE DATABASE
# --------------------------------------------------

try:

    initialize_database()

except Exception as error:

    print(
        f"Application database initialization failed: {str(error)}"
    )

    raise