
from SCORING.skill_matching import match_employee_skills


# --------------------------------------------------
# TECHNOLOGY FIT SCORING
# Maximum Score: 40
# Must-Have Skills: 32 Points
# Good-to-Have Skills: 8 Points
# --------------------------------------------------

MAX_SCORE = 40


def normalize_skill(skill):

    if not isinstance(skill, str):
        return None

    skill = skill.strip().lower()

    return skill if skill else None


async def calculate_technology_fit(job_skills, bench_employees):

    # --------------------------------------------------
    # 1. VALIDATE AND COLLECT JOB SKILLS
    # --------------------------------------------------

    if not isinstance(job_skills, list) or not job_skills:

        return {
            "score": 0,
            "max_score": MAX_SCORE,
            "applicable": False,
            "reason": "No job skills available",
            "matched_skills": [],
            "missing_skills": [],
            "matching_employees": []
        }

    must_have_skills = set()
    good_to_have_skills = set()

    for skill in job_skills:

        if not isinstance(skill, dict):
            continue

        name = normalize_skill(skill.get("name"))

        if not name:
            continue

        category = skill.get("category")

        if isinstance(category, str):
            category = category.strip().lower()

        if category == "must_have":
            must_have_skills.add(name)

        elif category == "good_to_have":
            good_to_have_skills.add(name)

    # Remove duplicates across categories
    good_to_have_skills -= must_have_skills

    if not must_have_skills and not good_to_have_skills:

        return {
            "score": 0,
            "max_score": MAX_SCORE,
            "applicable": False,
            "reason": "No valid categorized job skills found",
            "matched_skills": [],
            "missing_skills": [],
            "matching_employees": []
        }

    # --------------------------------------------------
    # 2. DETERMINE SKILLS TO MATCH
    # --------------------------------------------------

    skills_to_match = must_have_skills | good_to_have_skills

    # --------------------------------------------------
    # 3. SEMANTIC SKILL MATCHING USING GEMINI
    # --------------------------------------------------

    bench_employees = bench_employees or []

    employee_results = await match_employee_skills(
        required_skills=sorted(skills_to_match),
        bench_employees=bench_employees
    )

    bench_skills = set()
    matching_employees = []

    for employee_result in employee_results:

        employee_matched = {
            normalize_skill(skill)
            for skill in employee_result.get("matched_skills", [])
        }

        employee_matched.discard(None)

        bench_skills.update(employee_matched)

        if employee_matched:

            matching_employees.append({
                "employee_id": employee_result.get("employee_id"),
                "employee_name": employee_result.get("employee_name"),
                "matched_skills": sorted(employee_matched)
            })

    # --------------------------------------------------
    # 4. IDENTIFY MATCHED AND MISSING SKILLS
    # --------------------------------------------------

    matched_must_have = must_have_skills & bench_skills
    missing_must_have = must_have_skills - matched_must_have

    matched_good_to_have = good_to_have_skills & bench_skills
    missing_good_to_have = good_to_have_skills - matched_good_to_have

    # --------------------------------------------------
    # 5. CALCULATE CATEGORY SCORES
    # --------------------------------------------------

    must_have_score = 0
    good_to_have_score = 0

    if must_have_skills and good_to_have_skills:

        must_have_score = (
            len(matched_must_have) / len(must_have_skills)
        ) * 32

        good_to_have_score = (
            len(matched_good_to_have) / len(good_to_have_skills)
        ) * 8

    elif must_have_skills:

        must_have_score = (
            len(matched_must_have) / len(must_have_skills)
        ) * 40

    elif good_to_have_skills:

        good_to_have_score = (
            len(matched_good_to_have) / len(good_to_have_skills)
        ) * 40

    # --------------------------------------------------
    # 6. CALCULATE TOTAL SCORE
    # --------------------------------------------------

    score = round(
        must_have_score + good_to_have_score,
        2
    )

    # --------------------------------------------------
    # 7. RETURN RESULTS
    # --------------------------------------------------

    return {
        "score": score,
        "max_score": MAX_SCORE,
        "applicable": True,

        "must_have_score": round(must_have_score, 2),
        "good_to_have_score": round(good_to_have_score, 2),

        "must_have_total": len(must_have_skills),
        "must_have_matched": len(matched_must_have),

        "good_to_have_total": len(good_to_have_skills),
        "good_to_have_matched": len(matched_good_to_have),

        "matched_must_have_skills": sorted(matched_must_have),
        "missing_must_have_skills": sorted(missing_must_have),

        "matched_good_to_have_skills": sorted(matched_good_to_have),
        "missing_good_to_have_skills": sorted(missing_good_to_have),

        "matched_skills": sorted(
            matched_must_have | matched_good_to_have
        ),

        "missing_skills": sorted(
            missing_must_have | missing_good_to_have
        ),

        "matching_employees": matching_employees
    }
