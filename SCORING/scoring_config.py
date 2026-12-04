
# --------------------------------------------------
# STAFFING AIOP SCORING CONFIGURATION
# --------------------------------------------------

SCORING_WEIGHTS = {
    "technology_fit": 40,
    "education": 15,
    "experience": 25,
    "salary_fit": 20
}


# --------------------------------------------------
# TOTAL SCORE VALIDATION
# --------------------------------------------------

TOTAL_WEIGHT = sum(SCORING_WEIGHTS.values())

if TOTAL_WEIGHT != 100:
    raise ValueError(
        f"Scoring weights must total 100. Current total: {TOTAL_WEIGHT}"
    )


# --------------------------------------------------
# SCORING FACTOR NAMES
# --------------------------------------------------

SCORING_FACTORS = list(SCORING_WEIGHTS.keys())


# --------------------------------------------------
# MAXIMUM SCORE
# --------------------------------------------------

MAXIMUM_SCORE = 100
