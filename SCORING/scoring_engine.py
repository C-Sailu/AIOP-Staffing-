
import math

from SCORING.bench_data import get_available_employees
from SCORING.scoring_config import SCORING_WEIGHTS

from SCORING.factors.technology_fit import calculate_technology_fit
from SCORING.factors.education import calculate_education
from SCORING.factors.experience import calculate_experience
from SCORING.factors.salary_fit import calculate_salary_fit


# --------------------------------------------------
# STAFFING AIOP SCORING ENGINE
# --------------------------------------------------

async def calculate_opportunity_score(job_data):

    # 1. VALIDATE JOB DATA

    if not isinstance(job_data, dict):
        raise ValueError("Job data must be a dictionary")

    # 2. LOAD AVAILABLE BENCH EMPLOYEES

    bench_employees = get_available_employees()

    # 3. EXTRACT JOB REQUIREMENTS

    job_skills = job_data.get("required_skills", [])
    job_education = job_data.get("required_education")
    job_experience = job_data.get("min_experience_years")
    salary_min_lpa = job_data.get("salary_min_lpa")
    salary_max_lpa = job_data.get("salary_max_lpa")

    # 4. EXECUTE INDIVIDUAL SCORING FACTORS

    technology_result = await calculate_technology_fit(
        job_skills,
        bench_employees
    )

    education_result = calculate_education(
        job_education,
        bench_employees
    )

    experience_result = calculate_experience(
        job_experience,
        bench_employees
    )

    salary_result = calculate_salary_fit(
        salary_min_lpa,
        salary_max_lpa,
        bench_employees
    )

    # 5. COLLECT FACTOR RESULTS

    factor_results = {
        "technology_fit": technology_result,
        "education": education_result,
        "experience": experience_result,
        "salary_fit": salary_result
    }

    missing_weights = (
        set(factor_results.keys()) - set(SCORING_WEIGHTS.keys())
    )

    if missing_weights:
        raise ValueError(
            f"Missing scoring weights: {sorted(missing_weights)}"
        )

    factor_scores = {}
    factor_max_scores = {}
    factor_applicability = {}
    factor_weighted_scores = {}

    total_earned_points = 0
    applicable_weight = 0

    # 6. CALCULATE APPLICABLE FACTOR SCORES

    for factor_name, result in factor_results.items():

        if not isinstance(result, dict):
            raise ValueError(
                f"Invalid result returned by {factor_name}"
            )

        weight = SCORING_WEIGHTS[factor_name]

        score = result.get("score", 0)
        max_score = result.get("max_score", 0)
        is_applicable = result.get("applicable", False)

        try:
            score = float(score)
            max_score = float(max_score)

        except (ValueError, TypeError):
            raise ValueError(
                f"Invalid score returned by {factor_name}"
            )

        if (
            not math.isfinite(score)
            or not math.isfinite(max_score)
            or max_score <= 0
            or score < 0
            or score > max_score
        ):
            raise ValueError(
                f"Score out of range for {factor_name}"
            )

        if not isinstance(is_applicable, bool):
            raise ValueError(
                f"Invalid applicability value for {factor_name}"
            )

        factor_scores[factor_name] = round(score, 2)
        factor_max_scores[factor_name] = round(max_score, 2)
        factor_applicability[factor_name] = is_applicable

        if is_applicable:

            weighted_score = (score / max_score) * weight

            factor_weighted_scores[factor_name] = round(
                weighted_score, 2
            )

            total_earned_points += weighted_score
            applicable_weight += weight

        else:
            factor_weighted_scores[factor_name] = 0

    # 7. NORMALIZE OVERALL SCORE TO 100

    if applicable_weight > 0:

        overall_score = round(
            (total_earned_points / applicable_weight) * 100,
            2
        )

    else:
        overall_score = 0

    # 8. IDENTIFY APPLICABLE AND UNAVAILABLE FACTORS

    applicable_factors = [
        factor
        for factor, applicable in factor_applicability.items()
        if applicable
    ]

    unavailable_factors = [
        factor
        for factor, applicable in factor_applicability.items()
        if not applicable
    ]

    # 9. GENERATE CLEAR SCORE EXPLANATION

    factor_explanations = []

    for factor_name in applicable_factors:

        score = factor_scores[factor_name]
        max_score = factor_max_scores[factor_name]
        weight = SCORING_WEIGHTS[factor_name]
        weighted_score = factor_weighted_scores[factor_name]

        percentage = round(
            (score / max_score) * 100, 2
        )

        readable_name = factor_name.replace("_", " ").title()

        factor_explanations.append(
            f"{readable_name}: {score}/{max_score} "
            f"({percentage}%), contributing "
            f"{weighted_score}/{weight} weighted points"
        )

    if factor_explanations:

        score_summary = (
            f"Overall score: {overall_score}/100. "
            + "; ".join(factor_explanations)
            + ". The overall score is calculated using the "
              "weighted average of applicable factors."
        )

    else:

        score_summary = (
            "Overall score: 0/100. No scoring factors "
            "were applicable, so the opportunity could not be evaluated."
        )

    if unavailable_factors:

        unavailable_details = []

        for factor_name in unavailable_factors:

            reason = factor_results[factor_name].get(
                "reason", "Required information is unavailable"
            )

            readable_name = factor_name.replace("_", " ").title()

            unavailable_details.append(
                f"{readable_name}: {reason}"
            )

        score_summary += (
            " Excluded factors: "
            + "; ".join(unavailable_details)
            + ". These factors were not included in the calculation."
        )

    # 10. PREPARE SCORING SUMMARY

    scoring_summary = {
        "total_earned_points": round(total_earned_points, 2),
        "applicable_weight": applicable_weight,
        "maximum_possible_weight": sum(SCORING_WEIGHTS.values()),
        "applicable_factors": applicable_factors,
        "unavailable_factors": unavailable_factors
    }

    # 11. RETURN COMPLETE SCORING RESULTS

    return {
        "factor_scores": factor_scores,
        "factor_max_scores": factor_max_scores,
        "factor_applicability": factor_applicability,
        "factor_weighted_scores": factor_weighted_scores,
        "overall_score": overall_score,
        "scoring_summary": scoring_summary,
        "score_summary": score_summary,
        "score_details": factor_results
    }
