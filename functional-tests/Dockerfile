# Docker image that runs the Selenium WebDriver functional tests
FROM python:3.12-slim

# Chromium browser and the matching ChromeDriver (used in headless mode)
RUN apt-get update \
    && apt-get install -y --no-install-recommends chromium chromium-driver \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /tests
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY conftest.py test_student_notes_ui.py ./

# Reports are written to /tests/reports (Jenkins mounts its workspace folder here):
#   junit.xml      -> published by Jenkins (Test Result page)
#   report.html    -> HTML report (archived)
#   screenshots/   -> PNG screenshot of every failed test
ENV BASE_URL=http://frontend:5000
CMD ["pytest", "-v", "-p", "no:cacheprovider", \
     "--junitxml=/tests/reports/junit.xml", \
     "--html=/tests/reports/report.html", "--self-contained-html", \
     "test_student_notes_ui.py"]
