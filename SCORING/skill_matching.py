import json
import re

from LLM.gemini_client import generate_response_async


# Cache results during application runtime
_SKILL_MATCH_CACHE = {}


def normalize_skill(skill):
    if not isinstance(skill, str):
        return None

    skill = skill.strip().lower()
    return skill if skill else None


def collect_employee_skills(bench_employees):
    unique_skills = set()

    for employee in bench_employees:
        if not isinstance(employee, dict):
            continue

        skills = employee.get("skills", [])

        if isinstance(skills, str):
            skills = skills.split(",")

        if not isinstance(skills, (list, tuple, set)):
            continue

        for skill in skills:
            normalized = normalize_skill(skill)

            if normalized:
                unique_skills.add(normalized)

    return sorted(unique_skills)


def extract_json(response_text):
    response_text = response_text.strip()

    # Remove Markdown code fences if Gemini returns them
    response_text = re.sub(
        r"^```(?:json)?\s*|\s*```$",
        "",
        response_text,
        flags=re.IGNORECASE
    )

    return json.loads(response_text)


async def identify_equivalent_skills(
    required_skills,
    employee_skills
):
    """
    Returns employee skill names that are equivalent
    to each required job skill.
    """

    cache_key = (
        tuple(sorted(required_skills)),
        tuple(sorted(employee_skills))
    )

    if cache_key in _SKILL_MATCH_CACHE:
        return _SKILL_MATCH_CACHE[cache_key]

    # Exact matches are handled without Gemini
    matches = {}

    for required in required_skills:

        matches[required] = []

        for employee_skill in employee_skills:

            if required == employee_skill:
                matches[required].append(employee_skill)

    # Remove exact matches from Gemini comparisons
    unmatched_required = [
        skill
        for skill in required_skills
        if not matches[skill]
    ]

    if not unmatched_required or not employee_skills:
        _SKILL_MATCH_CACHE[cache_key] = matches
        return matches

    prompt = f"""
You are a technical skill equivalence classification system.

Compare the required job skills with the employee skills.

CLASSIFICATIONS:

1. equivalent:
   Both skills represent the same technology or interchangeable
   technical terminology.

2. related:
   Skills are connected but are not interchangeable.

3. not_equivalent:
   Skills represent different technologies or capabilities.

4. uncertain:
   There is insufficient information to determine equivalence.

STRICT RULES:

- Only equivalent skills count as matches.
- Related skills must never count as matches.
- A general skill must not automatically satisfy a specialized skill.
- Do not infer skills that are not explicitly provided.
- Return comparisons for all required skills against the
  employee skill list.
- Do not invent employee skill names.

EXAMPLES:

CI/CD Pipelines vs CI/CD = equivalent
Java vs Core Java = equivalent
Kubernetes vs K8s = equivalent
AWS vs Amazon Web Services = equivalent
RESTful API Design vs REST API = related
Machine Learning vs Deep Learning = related
MySQL vs PostgreSQL = not_equivalent

Required skills:
{json.dumps(unmatched_required)}

Employee skills:
{json.dumps(employee_skills)}

Return valid JSON only in this format:

{{
    "results": [
        {{
            "required_skill": "CI/CD Pipelines",
            "employee_skill": "CI/CD",
            "classification": "equivalent",
            "reason": "Both refer to the same concept."
        }}
    ]
}}
"""

    try:
        response = await generate_response_async(
            prompt,
            temperature=0.1
        )

        result = extract_json(response)

        results = result.get("results", [])

        if not isinstance(results, list):
            raise ValueError("Invalid Gemini results format")

        valid_required = set(unmatched_required)
        valid_employee = set(employee_skills)

        for item in results:

            if not isinstance(item, dict):
                continue

            required = normalize_skill(
                item.get("required_skill")
            )

            employee = normalize_skill(
                item.get("employee_skill")
            )

            classification = item.get(
                "classification"
            )

            if (
                required in valid_required
                and employee in valid_employee
                and classification == "equivalent"
                and employee not in matches[required]
            ):
                matches[required].append(employee)

    except Exception as error:
        print(
            f"Skill matching warning: {error}. "
            "Using exact matches only."
        )

    _SKILL_MATCH_CACHE[cache_key] = matches

    return matches


async def match_employee_skills(
    required_skills,
    bench_employees
):
    """
    Maps equivalent employee skills back to individual employees.
    """

    normalized_required = {
        normalize_skill(skill): skill
        for skill in required_skills
        if normalize_skill(skill)
    }

    required_names = list(normalized_required.keys())

    unique_employee_skills = collect_employee_skills(
        bench_employees
    )

    equivalent_matches = await identify_equivalent_skills(
        required_names,
        unique_employee_skills
    )

    employee_results = []

    for employee in bench_employees:

        if not isinstance(employee, dict):
            continue

        skills = employee.get("skills", [])

        if isinstance(skills, str):
            skills = skills.split(",")

        if not isinstance(skills, (list, tuple, set)):
            skills = []

        employee_skills = {
            normalize_skill(skill)
            for skill in skills
            if normalize_skill(skill)
        }

        matched = []

        for required in required_names:

            equivalent_employee_skills = (
                equivalent_matches.get(required, [])
            )

            if any(
                skill in employee_skills
                for skill in equivalent_employee_skills
            ):
                matched.append(normalized_required[required])

        matched_set = set(matched)

        missing = [
            original
            for normalized, original in normalized_required.items()
            if original not in matched_set
        ]

        employee_results.append({
    "employee_id": employee.get("employee_id"),
    "employee_name": employee.get("employee_name"),
    "experience_years": employee.get("experience_years"),
    "matched_skills": sorted(matched),
    "missing_skills": sorted(missing)
})

    return employee_results
