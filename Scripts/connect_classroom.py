"""
Goldie - Step 1: connect to Google Classroom.

What this script does:
  1. Logs in as goldiepblcoach@gmail.com (opens your browser the first time only).
  2. Saves the login "pass" to token.json so Goldie never has to ask again.
  3. Finds the demo class and lists the teachers enrolled in it.

Run it from the project folder:
    python scripts/connect_classroom.py
"""

import os

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

# The permissions Goldie asks for. You approve these once in the browser.
SCOPES = [
    "https://www.googleapis.com/auth/classroom.courses.readonly",   # see the classes
    "https://www.googleapis.com/auth/classroom.rosters.readonly",   # see who is in them
    "https://www.googleapis.com/auth/classroom.profile.emails",     # see their email addresses
    "https://www.googleapis.com/auth/classroom.coursework.students",  # create assignments, read + grade submissions
    "https://www.googleapis.com/auth/classroom.announcements",      # post announcements
    "https://www.googleapis.com/auth/drive.readonly",               # read attached plans (never edit)
]

DEMO_CLASS_NAME = "PBL Coordination"  # matches any class whose name starts with this


def get_credentials():
    """Return valid Google credentials, logging in through the browser only if needed."""
    creds = None

    # 1. Reuse the saved pass if we have one.
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)

    # 2. If there is no pass, or it has expired, get a new one.
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())  # silent renewal, no browser needed
        else:
            flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
            creds = flow.run_local_server(port=0)  # opens the browser login

        # 3. Save the pass for next time.
        with open("token.json", "w") as f:
            f.write(creds.to_json())

    return creds


def main():
    creds = get_credentials()
    classroom = build("classroom", "v1", credentials=creds)

    # Find the demo class among the classes this account teaches.
    courses = classroom.courses().list(teacherId="me").execute().get("courses", [])
    print(f"Goldie teaches {len(courses)} class(es):")
    for c in courses:
        print(f"  - {c['name']}  (id: {c['id']})")

    demo = next((c for c in courses if c["name"].lower().startswith(DEMO_CLASS_NAME.lower())), None)
    if demo is None:
        print(f"\nCould not find a class starting with '{DEMO_CLASS_NAME}'. Check the name in Classroom.")
        return

    # List the PBL teachers (they are 'students' in this class).
    students = classroom.courses().students().list(courseId=demo["id"]).execute().get("students", [])
    print(f"\nTeachers enrolled in '{demo['name']}': {len(students)}")
    for s in students:
        profile = s["profile"]
        print(f"  - {profile['name']['fullName']}  <{profile.get('emailAddress', 'email hidden')}>")

    print("\n✅ Goldie is connected to Google Classroom.")


if __name__ == "__main__":
    main()
