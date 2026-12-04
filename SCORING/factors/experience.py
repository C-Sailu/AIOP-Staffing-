
import math


# --------------------------------------------------
# EXPERIENCE SCORING
# Maximum Score: 25
# --------------------------------------------------

MAX_SCORE = 25


def calculate_experience(job_min_experience, bench_employees):

    # No job experience requirement
    if job_min_experience is None:

        return {
            "score": 0,
            "max_score": MAX_SCORE,
            "applicable": False,
            "reason": "Job minimum experience is unavailable",
            "matching_employees": [],
            "employees_with_known_experience": 0,
            "total_bench_employees": len(bench_employees)
        }

    # Validate job experience requirement
    try:
        required_experience = float(job_min_experience)

    except (ValueError, TypeError):
        required_experience = None

    if (
        required_experience is None
        or not math.isfinite(required_experience)
        or required_experience < 0
    ):

        return {
            "score": 0,
            "max_score": MAX_SCORE,
            "applicable": False,
            "reason": "Invalid job experience requirement",
            "matching_employees": [],
            "employees_with_known_experience": 0,
            "total_bench_employees": len(bench_employees)
        }

    total_experience_score = 0
    matching_employees = []
    employees_with_known_experience = 0

    for employee in bench_employees:

        employee_experience = employee.get("experience_years")

        # Ignore missing or invalid employee experience
        try:
            employee_experience = float(employee_experience)

        except (ValueError, TypeError):
            continue

        if (
            not math.isfinite(employee_experience)
            or employee_experience < 0
        ):
            continue

        employees_with_known_experience += 1

        # Calculate partial experience match
        if required_experience == 0:
            employee_score = 1.0

        else:
            employee_score = min(
                employee_experience / required_experience,
                1.0
            )

        total_experience_score += employee_score

        # Identify employees meeting minimum experience
        if employee_experience >= required_experience:

            matching_employees.append({
                "employee_id": employee.get("employee_id"),
                "employee_name": employee.get("employee_name"),
                "experience_years": employee_experience
            })

    # No usable bench experience data
    if employees_with_known_experience == 0:

        return {
            "score": 0,
            "max_score": MAX_SCORE,
            "applicable": False,
            "reason": "No usable employee experience data",
            "matching_employees": [],
            "employees_with_known_experience": 0,
            "total_bench_employees": len(bench_employees)
        }

    # Average partial match across employees with known experience
    average_match = (
        total_experience_score / employees_with_known_experience
    )

    score = round(average_match * MAX_SCORE, 2)

    return {
        "score": score,
        "max_score": MAX_SCORE,
        "applicable": True,
        "required_experience_years": required_experience,
        "matching_employees": matching_employees,
        "matching_employee_count": len(matching_employees),
        "employees_with_known_experience": employees_with_known_experience,
        "total_bench_employees": len(bench_employees),
        "average_experience_match_percentage": round(
            average_match * 100, 2
        )
    }
