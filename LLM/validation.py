
def _is_valid_count(value):
    """True for a non-negative integer (bool is not accepted)."""
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and value >= 0
    )


def _is_valid_number(value):
    """True for a finite, non-negative numeric value."""
    if isinstance(value, bool):
        return False

    if not isinstance(value, (int, float)):
        return False

    return value >= 0 and value != float("inf") and value == value


def validate_job_data(job):

    errors = []
    warnings = []

    try:

        if not isinstance(job, dict):
            return {
                "is_valid": False,
                "errors": ["Job data must be a dictionary"],
                "warnings": []
            }

        # All fields expected from the extraction schema
        required_fields = [
            "company_name",
            "job_title",
            "skills",
            "total_openings",
            "location",
            "experience",
            "employment_type",
            "salary",
            "salary_min_lpa",
            "salary_max_lpa",
            "required_education",
            "min_experience_years",
            "max_experience_years",
            "industry"
        ]

        # Check missing fields
        for field in required_fields:
            if field not in job:
                errors.append(f"Missing field: {field}")

        # Check unexpected fields
        for field in job:
            if field not in required_fields:
                warnings.append(f"Unexpected field: {field}")

        # Validate text fields
        text_fields = [
            "company_name",
            "job_title",
            "location",
            "experience",
            "employment_type",
            "salary",
            "required_education",
            "industry"
        ]

        for field in text_fields:

            if field not in job:
                continue

            value = job[field]

            if value is not None and not isinstance(value, str):
                errors.append(f"{field} must be a string or null")

            elif isinstance(value, str) and not value.strip():
                errors.append(f"{field} cannot be an empty string")

        # Validate employment type
        allowed_employment_types = {
            "Full-time",
            "Part-time",
            "Contract",
            "Internship",
            "Temporary",
            "Freelance"
        }

        employment_type = job.get("employment_type")

        if (
            employment_type is not None
            and employment_type not in allowed_employment_types
        ):
            errors.append("Invalid employment_type")

        # Validate skills
        skills = job.get("skills")

        if not isinstance(skills, list):

            errors.append("Skills must be a list")

        else:

            for skill in skills:

                if not isinstance(skill, dict):
                    errors.append("Each skill must be a dictionary")
                    continue

                name = skill.get("name")

                if not isinstance(name, str) or not name.strip():
                    errors.append("Invalid skill name")
                    continue

                category = skill.get("category")

                if category not in {"must_have", "good_to_have"}:
                    errors.append(
                        f"Invalid category for skill: {name}"
                    )

                openings = skill.get("openings")

                if openings is not None and not _is_valid_count(openings):
                    errors.append(
                        f"Invalid openings for skill: {name}"
                    )

                # Check for unexpected skill fields
                allowed_skill_fields = {
                    "name",
                    "category",
                    "openings"
                }

                for field in skill:
                    if field not in allowed_skill_fields:
                        warnings.append(
                            f"Unexpected field '{field}' in skill: {name}"
                        )

            if not skills:
                warnings.append("No skills identified")

        # Validate total openings
        total = job.get("total_openings")

        if total is not None and not _is_valid_count(total):
            errors.append(
                "total_openings must be a non-negative integer or null"
            )

        # Validate salary values
        salary_min = job.get("salary_min_lpa")
        salary_max = job.get("salary_max_lpa")

        if salary_min is not None and not _is_valid_number(salary_min):
            errors.append(
                "salary_min_lpa must be a non-negative number or null"
            )

        if salary_max is not None and not _is_valid_number(salary_max):
            errors.append(
                "salary_max_lpa must be a non-negative number or null"
            )

        if (
            _is_valid_number(salary_min)
            and _is_valid_number(salary_max)
            and salary_min > salary_max
        ):
            errors.append(
                "salary_min_lpa cannot be greater than salary_max_lpa"
            )

        # Both salary bounds must be available or unavailable together
        if (salary_min is None) != (salary_max is None):
            errors.append(
                "Both salary_min_lpa and salary_max_lpa "
                "must be available together"
            )

        # Validate experience values
        min_experience = job.get("min_experience_years")
        max_experience = job.get("max_experience_years")

        if (
            min_experience is not None
            and not _is_valid_number(min_experience)
        ):
            errors.append(
                "min_experience_years must be a non-negative number or null"
            )

        if (
            max_experience is not None
            and not _is_valid_number(max_experience)
        ):
            errors.append(
                "max_experience_years must be a non-negative number or null"
            )

        if (
            _is_valid_number(min_experience)
            and _is_valid_number(max_experience)
            and min_experience > max_experience
        ):
            errors.append(
                "min_experience_years cannot be greater than "
                "max_experience_years"
            )

        # Warnings for unavailable information
        optional_fields = [
            "company_name",
            "job_title",
            "location",
            "experience",
            "employment_type",
            "salary",
            "salary_min_lpa",
            "salary_max_lpa",
            "required_education",
            "min_experience_years",
            "max_experience_years",
            "industry",
            "total_openings"
        ]

        for field in optional_fields:

            if field in job and job[field] is None:
                warnings.append(f"{field} is unavailable")

        return {
            "is_valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings
        }

    except Exception as error:

        return {
            "is_valid": False,
            "errors": [
                f"Unexpected validation error: {str(error)}"
            ],
            "warnings": warnings
        }
