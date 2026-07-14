"""
config/applicant_profile.py

Single source of truth for building the applicant_data dictionary
used by the Universal Browser Agent (htmlscratch.py, run_portal_bot.py).

Eliminates code duplication — both entry points call this function instead
of independently assembling the same dictionary from the same config imports.

Usage:
    from config.applicant_profile import build_applicant_data
    applicant_data = build_applicant_data()                     # uses default resume
    applicant_data = build_applicant_data("/path/to/resume.pdf")  # uses specific resume
"""

import os

from config.personals import (
    first_name, middle_name, last_name, email, phone_number, ats_password,
    current_city, street, state, zipcode, country,
    gender, ethnicity, disability_status, veteran_status,
)
from config.questions import (
    default_resume_path, years_of_experience, require_visa,
    website, linkedIn, us_citizenship, desired_salary, current_ctc,
    notice_period, linkedin_headline, linkedin_summary,
    cover_letter, user_information_all, recent_employer,
    confidence_level,
)


def build_applicant_data(resume_path: str = None) -> dict:
    """
    Build and return the standard applicant data dictionary for the Universal Browser Agent.

    This is the single source of truth for applicant data. All entry points
    (htmlscratch.py, run_portal_bot.py, runAiBot.py) should call this function
    instead of assembling the dict independently.

    Args:
        resume_path: Optional path to a specific resume file (e.g., an AI-generated
                     tailored resume). If None, uses default_resume_path from
                     config/questions.py.

    Returns:
        dict: Complete applicant profile ready to pass to run_agent().
    """
    resolved_resume = os.path.abspath(resume_path if resume_path else default_resume_path)

    # Build full name, handling empty middle name gracefully
    name_parts = [p for p in [first_name, middle_name, last_name] if p and p.strip()]
    full_name = " ".join(name_parts)

    return {
        "firstName": first_name,
        "middleName": middle_name,
        "lastName": last_name,
        "fullName": full_name,
        "email": email,
        "password": ats_password,
        "phone": phone_number,
        "city": current_city,
        "street": street,
        "state": state,
        "zipcode": zipcode,
        "country": country,
        "resumePath": resolved_resume,
        "yearsOfExperience": years_of_experience,
        "requireVisa": require_visa,
        "website": website,
        "linkedIn": linkedIn,
        "citizenship": us_citizenship,
        "desiredSalary": str(desired_salary),
        "currentCTC": str(current_ctc),
        "noticePeriod": str(notice_period),
        "headline": linkedin_headline,
        "summary": linkedin_summary,
        "coverLetter": cover_letter,
        "recentEmployer": recent_employer,
        "confidenceLevel": confidence_level,
        "gender": gender,
        "ethnicity": ethnicity,
        "disabilityStatus": disability_status,
        "veteranStatus": veteran_status,
        "userProfile": user_information_all,
    }
