
import math


# --------------------------------------------------
# SALARY FIT SCORING
# Maximum Score: 20
# --------------------------------------------------

MAX_SCORE = 20


def calculate_salary_fit(
    salary_min_lpa,
    salary_max_lpa,
    bench_employees,
    fixed_salary_lpa=None
):

    bench_employees = bench_employees or []

    # --------------------------------------------------
    # 1. Check job salary availability
    # --------------------------------------------------

    if (
        salary_min_lpa is None
        and salary_max_lpa is None
        and fixed_salary_lpa is None
    ):

        return {
            "score": 0,
            "max_score": MAX_SCORE,
            "applicable": False,
            "reason": "Job salary information unavailable",
            "matched_employees": [],
            "employees_with_known_salary": 0,
            "total_bench_employees": len(bench_employees)
        }

    # --------------------------------------------------
    # 2. Validate and process job salary information
    # --------------------------------------------------

    try:

        if any(
            isinstance(value, bool)
            for value in (
                salary_min_lpa,
                salary_max_lpa,
                fixed_salary_lpa
            )
            if value is not None
        ):
            raise ValueError

        salary_min = (
            float(salary_min_lpa)
            if salary_min_lpa is not None else None
        )

        salary_max = (
            float(salary_max_lpa)
            if salary_max_lpa is not None else None
        )

        fixed_salary = (
            float(fixed_salary_lpa)
            if fixed_salary_lpa is not None else None
        )

    except (ValueError, TypeError):

        return {
            "score": 0,
            "max_score": MAX_SCORE,
            "applicable": False,
            "reason": "Invalid job salary information",
            "matched_employees": [],
            "employees_with_known_salary": 0,
            "total_bench_employees": len(bench_employees)
        }

    # --------------------------------------------------
    # 3. Validate salary values
    # --------------------------------------------------

    salary_values = [salary_min, salary_max, fixed_salary]

    if any(
        value is not None
        and (not math.isfinite(value) or value < 0)
        for value in salary_values
    ):

        return {
            "score": 0,
            "max_score": MAX_SCORE,
            "applicable": False,
            "reason": "Invalid job salary range",
            "matched_employees": [],
            "employees_with_known_salary": 0,
            "total_bench_employees": len(bench_employees)
        }

    if (
        salary_min is not None
        and salary_max is not None
        and salary_min > salary_max
    ):

        return {
            "score": 0,
            "max_score": MAX_SCORE,
            "applicable": False,
            "reason": "Invalid job salary range",
            "matched_employees": [],
            "employees_with_known_salary": 0,
            "total_bench_employees": len(bench_employees)
        }

    # --------------------------------------------------
    # 4. Handle fixed salary fallback
    # --------------------------------------------------

    if fixed_salary is not None:

        if salary_min is not None or salary_max is not None:

            return {
                "score": 0,
                "max_score": MAX_SCORE,
                "applicable": False,
                "reason": "Provide either fixed salary or salary range, not both",
                "matched_employees": [],
                "employees_with_known_salary": 0,
                "total_bench_employees": len(bench_employees)
            }

        salary_min = fixed_salary
        salary_max = fixed_salary

    # --------------------------------------------------
    # 5. Compare employee expected salaries
    # --------------------------------------------------

    matched_employees = []
    employees_with_known_salary = 0

    for employee in bench_employees:

        if not isinstance(employee, dict):
            continue

        expected_salary = employee.get("expected_salary_lpa")

        try:

            if expected_salary is None or isinstance(expected_salary, bool):
                continue

            expected_salary = float(expected_salary)

        except (ValueError, TypeError):
            continue

        if (
            not math.isfinite(expected_salary)
            or expected_salary < 0
        ):
            continue

        employees_with_known_salary += 1


        meets_maximum = (
        salary_max is None
        or expected_salary <= salary_max
)

        if meets_maximum:

            matched_employees.append({
                "employee_id": employee.get("employee_id"),
                "employee_name": employee.get("employee_name"),
                "expected_salary_lpa": expected_salary
            })

    # --------------------------------------------------
    # 6. Check usable employee salary data
    # --------------------------------------------------

    if employees_with_known_salary == 0:

        return {
            "score": 0,
            "max_score": MAX_SCORE,
            "applicable": False,
            "reason": "No usable employee salary data",
            "matched_employees": [],
            "employees_with_known_salary": 0,
            "total_bench_employees": len(bench_employees)
        }

    # --------------------------------------------------
    # 7. Calculate salary fit score
    # --------------------------------------------------

    match_percentage = (
        len(matched_employees) / employees_with_known_salary
    ) * 100

    score = round(
        (match_percentage / 100) * MAX_SCORE,
        2
    )

    # --------------------------------------------------
    # 8. Return scoring result
    # --------------------------------------------------

    return {
        "score": score,
        "max_score": MAX_SCORE,
        "applicable": True,
        "salary_min_lpa": salary_min,
        "salary_max_lpa": salary_max,
        "fixed_salary_lpa": fixed_salary,
        "matched_employees": matched_employees,
        "matched_employee_count": len(matched_employees),
        "employees_with_known_salary": employees_with_known_salary,
        "total_bench_employees": len(bench_employees),
        "match_percentage": round(match_percentage, 2)
    }
