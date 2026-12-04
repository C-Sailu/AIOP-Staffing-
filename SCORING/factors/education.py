
# --------------------------------------------------
# EDUCATION SCORING
# Maximum Score: 15
# --------------------------------------------------

EDUCATION_LEVELS = {
    "diploma": 1,

    "bachelor": 2,
    "bachelor's": 2,
    "bachelors": 2,
    "undergraduate": 2,
    "b.tech": 2,
    "btech": 2,
    "b.e": 2,
    "be": 2,
    "bca": 2,
    "b.sc": 2,
    "bsc": 2,

    "master": 3,
    "master's": 3,
    "masters": 3,
    "postgraduate": 3,
    "m.tech": 3,
    "mtech": 3,
    "m.e": 3,
    "me": 3,
    "mca": 3,
    "m.sc": 3,
    "msc": 3,
    "mba": 3,

    "phd": 4,
    "doctorate": 4,
    "doctoral": 4
}


def get_education_level(education):

    if not isinstance(education, str) or not education.strip():
        return 0

    education = education.lower().strip()

    # Normalize common qualification variations
    education = education.replace("bachelor of technology", "b.tech")
    education = education.replace("bachelor of engineering", "b.e")
    education = education.replace("master of technology", "m.tech")
    education = education.replace("master of engineering", "m.e")

    # Check exact qualification first
    if education in EDUCATION_LEVELS:
        return EDUCATION_LEVELS[education]

    # Check qualification keywords
    for qualification, level in EDUCATION_LEVELS.items():

        if qualification in education:
            return level

    return 0


def calculate_education(job_education, bench_employees):

    # No education requirement: factor is not applicable
    if not isinstance(job_education, str) or not job_education.strip():

        return {
            "score": 0,
            "max_score": 10,
            "applicable": False,
            "reason": "Job education requirement is unavailable",
            "matching_employees": [],
            "employees_with_known_education": 0,
            "total_bench_employees": len(bench_employees)
        }

    required_level = get_education_level(job_education)

    # Job education could not be interpreted
    if required_level == 0:

        return {
            "score": 0,
            "max_score": 10,
            "applicable": False,
            "reason": "Job education requirement could not be identified",
            "matching_employees": [],
            "employees_with_known_education": 0,
            "total_bench_employees": len(bench_employees)
        }

    matching_employees = []
    employees_with_known_education = 0

    for employee in bench_employees:

        employee_education = employee.get("education")

        employee_level = get_education_level(
            employee_education
        )

        # Ignore employees whose education is missing or unknown
        if employee_level == 0:
            continue

        employees_with_known_education += 1

        # Higher qualification satisfies lower qualification
        if employee_level >= required_level:

            matching_employees.append({
                "employee_id": employee.get("employee_id"),
                "employee_name": employee.get("employee_name"),
                "education": employee_education
            })

    # No usable bench education data: exclude this factor
    if employees_with_known_education == 0:

        return {
            "score": 0,
            "max_score": 15,
            "applicable": False,
            "reason": "No usable employee education data",
            "matching_employees": [],
            "employees_with_known_education": 0,
            "total_bench_employees": len(bench_employees)
        }

    # Score based only on employees with known education
    match_percentage = (
        len(matching_employees) / employees_with_known_education
    ) * 100

    score = round(
        (match_percentage / 100) * 15,
        2
    )

    return {
        "score": score,
        "max_score": 15,
        "applicable": True,
        "required_education": job_education,
        "required_education_level": required_level,
        "matching_employees": matching_employees,
        "matching_employee_count": len(matching_employees),
        "employees_with_known_education": employees_with_known_education,
        "total_bench_employees": len(bench_employees),
        "match_percentage": round(match_percentage, 2)
    }
