"""
Centralized CSS/XPath selectors for LinkedIn.

All selectors live in ONE place.
When LinkedIn changes their UI, update here — not across 10 files.
"""


class LinkedInSelectors:
    # ── Job Search ────────────────────────────────────────────────────────────
    JOB_CARD            = "li.scaffold-layout__list-item"
    JOB_CARD_TITLE      = "a.job-card-list__title"
    JOB_CARD_COMPANY    = "span.job-card-container__primary-description"
    JOB_CARD_LOCATION   = "li.job-card-container__metadata-item"

    # ── Job Detail Panel ─────────────────────────────────────────────────────
    JOB_TITLE           = ".job-details-jobs-unified-top-card__job-title"
    JOB_COMPANY         = ".job-details-jobs-unified-top-card__company-name"
    JOB_LOCATION        = ".job-details-jobs-unified-top-card__bullet"
    JOB_DESCRIPTION     = "#job-details"
    JOB_INSIGHT         = ".job-details-jobs-unified-top-card__job-insight"
    ABOUT_COMPANY       = ".jobs-company__box"
    HR_CARD             = ".hirer-card__hirer-information"
    HR_NAME             = ".hirer-card__hirer-information a"

    # ── Easy Apply Modal ─────────────────────────────────────────────────────
    EASY_APPLY_BUTTON   = "button.jobs-apply-button"
    MODAL_CONTAINER     = ".jobs-easy-apply-content"
    MODAL_HEADER        = ".t-24.t-bold"

    # ── Modal Navigation Buttons ─────────────────────────────────────────────
    NEXT_BUTTON         = "button[aria-label='Continue to next step']"
    REVIEW_BUTTON       = "button[aria-label='Review your application']"
    SUBMIT_BUTTON       = "button[aria-label='Submit application']"
    DONE_BUTTON         = "button[aria-label='Dismiss']"
    DISCARD_BUTTON      = "button[data-control-name='discard_application_confirm_btn']"

    # ── Form Fields ──────────────────────────────────────────────────────────
    FORM_SECTION        = ".jobs-easy-apply-form-section__grouping"
    FORM_LABEL          = "label, .fb-dash-form-element__label"
    FORM_TEXT           = "input[type='text'], input[type='number'], input[type='email'], input[type='tel']"
    FORM_TEXTAREA       = "textarea"
    FORM_SELECT         = "select"
    FORM_RADIO          = "input[type='radio']"
    FORM_CHECKBOX       = "input[type='checkbox']"
    FORM_FILE           = "input[type='file']"

    # ── Pagination ───────────────────────────────────────────────────────────
    NEXT_PAGE_BUTTON    = "button[aria-label='View next page']"
    JOB_COUNT           = ".jobs-search-results-list__subtitle"
