"""Three SYNTHETIC emails that reproduce the three failures Sentry exposed on my real inbox.
Companies, people and addresses are made up. Each one mirrors a real email's shape:

  lantern   a forwarded drive whose only date is the forwarding header ("On ... wrote:")
            (real case: ArisInfra; v4 took 10:30 AM, 22 Oct as the deadline)
  tamarisk  an internship with a "January 2027 start" and no batch
            (real case: several emails; the check caught "start date is not a batch")
  gulmohar  a branch list that never says "branch" ("B.Tech in Production, Industrial or Mechanical")
            (real case: Gemba Concepts; v4 left the branches out -> false ELIGIBLE)

These are for the public demo and the Conversations screenshots: prompts for them can be sent
to Sentry because nothing in them is real.
"""
import csv
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import format_datetime
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
OUT = Path(__file__).resolve().parent.parent / "data" / "fixtures" / "traps"
OUT.mkdir(parents=True, exist_ok=True)


def write(name, subject, day, hour, body):
    m = EmailMessage()
    m["From"] = "Placement Cell <placements@college.example.edu>"
    m["To"] = "students-2027@college.example.edu"
    m["Subject"] = subject
    m["Date"] = format_datetime(datetime(2026, 10, day, hour, 5, tzinfo=IST))
    m.set_content(body)
    (OUT / f"{name}.eml").write_bytes(bytes(m))


write("lantern", "Fwd: Winter Internship at Lantern Logistics | January 2027", 23, 12, """---------- Forwarded message ---------
From: Placement Cell <placements@college.example.edu>
Date: Thu, Oct 22, 2026 at 10:30 AM
Subject: Winter Internship at Lantern Logistics

On Thu, Oct 22, 2026 at 10:30 AM Placement Cell <placements@college.example.edu> wrote:

Dear Students,

Lantern Logistics is offering a Winter Internship in Supply Chain Analytics.
Interested students may apply through the placement portal.
Duration: 8 weeks. Stipend: Rs 15,000 per month.

Regards,
Placement Cell""")

write("tamarisk", "Tamarisk Labs - Research Intern (January 2027 start)", 21, 10, """Dear Students,

Tamarisk Labs invites applications for Research Intern.

Internship start: January 2027
Duration: 6 months
CGPA: 7.0 and above
Register on the portal by 30th October 2026.

Placement Cell""")

write("gulmohar", "Campus hiring: Gulmohar Consulting - Graduate Engineering Trainee", 22, 11, """Dear Students,

Please find below the details of the opportunity:

   - Qualification: B.Tech in Production, Industrial, or Mechanical
   Engineering (Batch 2027)
   - Role: Graduate Engineering Trainee
   - Stipend: Rs 20,000 per month during training
   - Location: Pan India

Register on the portal by 29th October 2026.

Placement Cell""")

cols = ["id", "is_drive", "company", "role", "min_cgpa", "min_percentage", "branches", "batch_years",
        "max_active_backlogs", "deadline", "eligible", "notes"]
rows = [
    {"id": "lantern", "is_drive": "Y", "company": "Lantern Logistics", "role": "Winter Internship in Supply Chain Analytics",
     "eligible": "Y", "notes": "no deadline in the email; the only date is the forwarding header"},
    {"id": "tamarisk", "is_drive": "Y", "company": "Tamarisk Labs", "role": "Research Intern", "min_cgpa": "7.0",
     "deadline": "2026-10-30T23:59", "eligible": "Y", "notes": "January 2027 is a start date, not a batch; no batch or branch stated"},
    {"id": "gulmohar", "is_drive": "Y", "company": "Gulmohar Consulting", "role": "Graduate Engineering Trainee",
     "branches": "Production;Industrial;Mechanical", "batch_years": "2027", "deadline": "2026-10-29T23:59",
     "eligible": "N", "notes": "branch list never says 'branch'; CSBS is not eligible"},
]
with open(OUT / "labels.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=cols)
    w.writeheader()
    for r in rows:
        w.writerow({c: r.get(c, "") for c in cols})
print("wrote", sorted(p.name for p in OUT.iterdir()))
