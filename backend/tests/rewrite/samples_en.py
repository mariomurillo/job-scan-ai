"""Synthetic English resumes for the rewrite tests (no real personal data)."""
# ruff: noqa: E501

RESUME_BULLETS = """Alex Sample
alex.sample@example.com | (555) 010-1111 | Denver, CO

SUMMARY
Backend engineer with seven years of experience building payment services. Focused on reliability and clear APIs.

EXPERIENCE
Senior Backend Engineer, Orbit Systems, Jan 2020 - Present
- Built Python and PostgreSQL services that cut latency by 40% for 2M users.
- Led a team of 5 engineers and mentored three juniors.
Backend Developer, Lumen Works, 2016 - 2019
- Migrated a monolith to Docker and Kubernetes in 6 months.
- Wrote automated tests with pytest.

EDUCATION
B.S. Computer Science, Riverside University, 2015

SKILLS
Languages: Python, SQL, Go
Tools: Docker, Kubernetes, Git
"""

RESUME_TITLE_BELOW = """Robin Example
robin.example@example.com

PROFESSIONAL SUMMARY
Data analyst who turns messy data into decisions for product teams.

WORK EXPERIENCE
Cobalt Analytics    Mar 2019 - Present
Data Analyst
- Designed Tableau dashboards used by 120 managers.
- Automated Excel reports with Python and saved 15 hours per week.

Fernway Retail    2015 - 2019
Junior Analyst
- Wrote SQL queries for forecasting and pricing studies.

EDUCATION
M.S. Statistics, Harbor University, 2015

TECHNICAL SKILLS
SQL, Python, Tableau, Excel
"""

RESUME_PARAGRAPHS = """Sam Placeholder
sam.placeholder@example.com | Austin, TX

SUMMARY
Project manager who delivers software on time. Strong at stakeholder communication.

EXPERIENCE
Project Manager
Granite Labs | Austin, TX | 2018 - 2023
Managed a portfolio of six software projects with a budget of $2M. Reduced delivery delays by 25%. Coordinated four teams across two time zones.

Project Coordinator
Pine Studio | 2014 - 2018
Scheduled releases and tracked risks for web projects.

EDUCATION
B.A. Business Administration, Lakeside College, 2013

SKILLS
Project management, communication, Agile, Jira
"""

RESUME_NO_EXPERIENCE = """Pat Student
pat.student@example.com

SUMMARY
Recent graduate looking for a first role in data analysis with strong skills in statistics and Python programming.

EDUCATION
B.S. Mathematics, Hillcrest University, 2025

PROJECTS
Built a forecasting model with Python and pandas for a course project on retail demand.
Created a dashboard in Tableau to explore public transport data.

SKILLS
Python, SQL, Excel, statistics, communication, teamwork, data analysis, problem solving
"""

SHORT_TEXT = "Jane Doe\njane@example.com\nSummary of my work."
ALL = {
    "bullets": RESUME_BULLETS,
    "title_below": RESUME_TITLE_BELOW,
    "paragraphs": RESUME_PARAGRAPHS,
}
