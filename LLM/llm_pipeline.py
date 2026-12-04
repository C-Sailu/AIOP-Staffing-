
import re
import asyncio

from .extraction import extract_job_details
from .validation import validate_job_data
from .error_handler import handle_error


# One first attempt plus one retry
MAX_ATTEMPTS = 2


# Supported employment types
EMPLOYMENT_TYPES = {
    "full-time": "Full-time",
    "part-time": "Part-time",
    "contract": "Contract",
    "internship": "Internship",
    "temporary": "Temporary",
    "freelance": "Freelance"
}


def normalize_employment_type(value):

    if not isinstance(value, str):
        return None

    value = value.strip().lower()
    value = re.sub(r"[\s–—]+", "-", value)

    return EMPLOYMENT_TYPES.get(value)


def extract_employment_type(job):

    extensions = job.get("extensions", [])

    for item in extensions:

        if isinstance(item, str):

            normalized = normalize_employment_type(item)

            if normalized:
                return normalized

    description = job.get("description") or ""

    pattern = (
        r"employment\s+type\s*[:\-]\s*"
        r"(full[\s-]time|part[\s-]time|contract|"
        r"internship|temporary|freelance)\b"
    )

    match = re.search(pattern, description, re.IGNORECASE)

    if match:
        return normalize_employment_type(match.group(1))

    return None


def extract_salary(job):
    """
    Extract salary from structured SerpAPI extensions.
    If unavailable, Gemini extraction is preserved.
    """

    extensions = job.get("extensions", [])

    for item in extensions:

        if not isinstance(item, str):
            continue

        if re.search(
            r"[₹$€£]|\bINR\b|\bLPA\b|\blakhs?\b|\bcrores?\b",
            item,
            re.IGNORECASE
        ):
            return item.strip()

    return None


def enrich_job_data(extracted_data, original_job):

    # Preserve reliable SerpAPI information
    extracted_data["company_name"] = (
        original_job.get("company_name")
        or extracted_data.get("company_name")
    )

    extracted_data["job_title"] = (
        original_job.get("job_title")
        or original_job.get("title")
        or extracted_data.get("job_title")
    )

    extracted_data["location"] = (
        original_job.get("location")
        or extracted_data.get("location")
    )

    # Recover employment type
    employment_type = extract_employment_type(original_job)

    if employment_type is None:
        employment_type = normalize_employment_type(
            extracted_data.get("employment_type")
        )

    extracted_data["employment_type"] = employment_type

    # Recover salary from SerpAPI extensions
    salary = extract_salary(original_job)

    if salary is not None:
        extracted_data["salary"] = salary

    # Preserve experience from SerpAPI when available
    extensions = original_job.get("extensions", [])

    if not extracted_data.get("experience"):

        for item in extensions:

            if isinstance(item, str) and re.search(
                r"\b(years?|yrs?)\b|\bfresher\b",
                item,
                re.IGNORECASE
            ):
                extracted_data["experience"] = item
                break
    return extracted_data

    
async def process_job(job):

    last_result = None

    for attempt in range(1, MAX_ATTEMPTS + 1):

        retry_wait = 0

        try:

            # Step 1: Gemini extraction
            extracted_data = await extract_job_details(
                job,
                temperature=0.0
            )

            # Step 2: Enrichment
            extracted_data = enrich_job_data(
                extracted_data,
                job
            )

            # Step 3: Validation
            validation_result = validate_job_data(extracted_data)

            # Step 4: Return on success
            if validation_result["is_valid"]:

                return {
                    "success": True,
                    "message": "Hiring requirements extracted successfully",
                    "data": extracted_data,
                    "errors": [],
                    "warnings": validation_result["warnings"]
                }

            # Validation failed: remember result and retry once
            last_result = {
                "success": False,
                "message": "Job data validation failed",
                "data": extracted_data,
                "errors": validation_result["errors"],
                "warnings": validation_result["warnings"]
            }

        except Exception as error:

            error_result = handle_error(error)

            last_result = {
                "success": False,
                "message": error_result.get("message", str(error)),
                "data": None,
                "errors": [error_result],
                "warnings": []
            }

            # Authentication and empty-input errors are never retried
            if not error_result.get("retryable", True):
                break

            retry_wait = error_result.get("retry_after_seconds", 0)

        if attempt < MAX_ATTEMPTS and retry_wait:
            await asyncio.sleep(retry_wait)

    return last_result
