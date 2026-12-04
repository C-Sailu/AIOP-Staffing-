
import os
import pandas as pd
from pathlib import Path

# --------------------------------------------------
# FILE PATH
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
BENCH_FILE = BASE_DIR / "bench_employees.csv"


# --------------------------------------------------
# REQUIRED CSV COLUMNS
# --------------------------------------------------

REQUIRED_COLUMNS = [
    "employee_id",
    "employee_name",
    "skills",
    "education",
    "experience_years",
    "industry_experience",
    "bench_status",
    "expected_salary_lpa"
]


# --------------------------------------------------
# LOAD BENCH EMPLOYEE DATA
# --------------------------------------------------

def load_bench_data():

    if not os.path.exists(BENCH_FILE):
        raise FileNotFoundError(
            f"Bench employee CSV file not found: {BENCH_FILE}"
        )

    try:
        df = pd.read_csv(BENCH_FILE)

    except Exception as error:
        raise RuntimeError(
            f"Failed to read bench employee data: {str(error)}"
        )

    # --------------------------------------------------
    # CHECK REQUIRED COLUMNS
    # --------------------------------------------------

    missing_columns = [
        column for column in REQUIRED_COLUMNS
        if column not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing required CSV columns: {missing_columns}"
        )

    # --------------------------------------------------
    # REMOVE INVALID EMPLOYEE RECORDS
    # --------------------------------------------------

    df = df.dropna(subset=["employee_id"])

    df = df.drop_duplicates(
        subset=["employee_id"],
        keep="first"
    )

    # --------------------------------------------------
    # CLEAN TEXT COLUMNS
    # --------------------------------------------------

    text_columns = [
        "employee_id",
        "employee_name",
        "skills",
        "education",
        "industry_experience",
        "bench_status"
    ]

    for column in text_columns:

        df[column] = (
            df[column]
            .fillna("")
            .astype(str)
            .str.strip()
        )

    # --------------------------------------------------
    # CONVERT EXPERIENCE TO NUMERIC
    # --------------------------------------------------

    df["experience_years"] = pd.to_numeric(
        df["experience_years"],
        errors="coerce"
    )

    # Preserve missing experience as None.
    # Do not replace missing experience with zero.

    df["experience_years"] = (
        df["experience_years"]
        .astype(object)
        .where(df["experience_years"].notna(), None)
    )

    # --------------------------------------------------
    # CONVERT EXPECTED SALARY TO NUMERIC
    # --------------------------------------------------

    df["expected_salary_lpa"] = pd.to_numeric(
        df["expected_salary_lpa"],
        errors="coerce"
    )

    # Preserve missing salary as None.

    df["expected_salary_lpa"] = (
        df["expected_salary_lpa"]
        .astype(object)
        .where(df["expected_salary_lpa"].notna(), None)
    )

    # --------------------------------------------------
    # NORMALIZE BENCH STATUS
    # --------------------------------------------------

    df["bench_status"] = (
        df["bench_status"]
        .str.lower()
        .str.strip()
    )

    # --------------------------------------------------
    # NORMALIZE EMPLOYEE SKILLS
    # --------------------------------------------------

    df["skills"] = df["skills"].apply(
        lambda value: [
            skill.strip().lower()
            for skill in value.split(",")
            if skill.strip()
        ]
    )

    # --------------------------------------------------
    # RETURN EMPLOYEE RECORDS
    # --------------------------------------------------

    return df.to_dict(orient="records")


# --------------------------------------------------
# GET AVAILABLE BENCH EMPLOYEES
# --------------------------------------------------

def get_available_employees():

    employees = load_bench_data()

    available_employees = [
        employee
        for employee in employees
        if employee["bench_status"] == "available"
    ]

    return available_employees


# --------------------------------------------------
# GET TOTAL BENCH EMPLOYEE COUNT
# --------------------------------------------------

def get_bench_employee_count():

    employees = load_bench_data()

    return len(employees)


# --------------------------------------------------
# GET AVAILABLE EMPLOYEE COUNT
# --------------------------------------------------

def get_available_employee_count():

    employees = get_available_employees()

    return len(employees)
