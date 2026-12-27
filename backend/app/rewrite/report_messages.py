"""English texts of the report items (plan 17d2). `{n}`, `{m}`, `{phrases}`, `{section}` only."""

MESSAGES: dict[str, str] = {
    "declined": "You declined this change.",
    "unknown": "The generator does not handle this recommendation yet.",
    "partial": "The proposed change is not enough for this check to pass. Review your resume file.",
    "unavailable": "Regenerate this draft to get a proposal for this recommendation.",
    "contact_email": "We never add contact details. Add your email to your resume file "
    "and scan again.",
    "contact_phone": "We never add contact details. Add your phone number to your resume "
    "file and scan again.",
    "address_needs_input": "We cannot know where you live. Confirm your city and state or "
    "country and we will add it to the contact line.",
    "address_fixed": "Your confirmed location is in the contact line.",
    "summary": "A summary built only from skills already in your resume.",
    "summary_cannot": "We can only build a summary from what your resume already says, and "
    "that is not enough here. Write a short summary in your resume file.",
    "headings": "Section names were changed to standard ones.",
    "headings_missing": "Your resume has no {section} section and we do not create sections.",
    "title": "Your own matching job title is shown under your name.",
    "title_cannot": "The job title in the posting does not appear in your resume. We do not "
    "change or add job titles.",
    "date_formatting": "Dates are copied exactly as written. Fix the date format in your "
    "resume file.",
    "education_match": "Education is copied exactly as written. We never add or change degrees.",
    "file_type": "The generated file is a standard DOCX with selectable text and a simple "
    "file name.",
    "measurable_results": "Figures can only come from you. You can add a result you confirm "
    "in 'Add your own experience'.",
    "words_fixed": "Words: {n} → {m}. We propose removing bullets with no skill from the "
    "posting and no figure. Review each one.",
    "words_partly": "Words: {n} → {m}. That is still above 1,000: every remaining bullet "
    "mentions a posting skill or a figure, so we did not remove more.",
    "words_unfixable": "Your resume has {n} words. Every bullet mentions a posting skill or "
    "a figure, so nothing can be removed safely. Shorten it yourself if you want.",
    "words_short": "Your resume has {n} words. We cannot add content that is not yours. You "
    "can add experience you confirm in 'Add your own experience'.",
    "words_short_fixed": "Words: {n} → {m}. The generated resume is within the recommended range.",
    "resume_tone": "We keep your wording. Replace these buzzwords in your resume file: {phrases}.",
    "web_presence": "We never add links. Add your LinkedIn URL to your resume file and scan again.",
    "job_level_match": "Years of experience come from your dates, which are copied exactly.",
    "fonts": "The generated file uses one standard font.",
    "font_size": "The generated file uses 10.5 to 11 pt body text.",
    "tables": "The generated file has no tables.",
    "columns": "The generated file is a single column.",
    "images": "The generated file has no images.",
    "header_footer": "Everything is in the main body of the generated file; nothing is in a "
    "header, footer or text box.",
    "pages_in_range": "Estimated pages of the generated file: {m} (your file had {n}). The "
    "simple layout is shorter.",
    "pages_fixed": "Estimated pages: {n} → {m}, with tighter spacing and by removing the "
    "proposed bullets. This is an estimate; the final count depends on your word "
    "processor.",
    "pages_partly": "Estimated pages: {n} → {m}. Still above two pages; we did not remove "
    "bullets that mention a posting skill or a figure.",
    "pages_unfixable": "Estimated pages: {n}. Nothing can be removed safely and we never "
    "remove whole jobs. Shorten it yourself if you want.",
    "training_reclassified": "A short overlapping training engagement was grouped under "
    "Certifications, Training & Awards.",
}
