"""Generate backend/app/data/jobs.json (synthetic sample jobs for offline use).

Run:  python backend/scripts/generate_sample_jobs.py
Deterministic (seeded) so diffs stay clean. These are FAKE jobs for demo/testing only.
"""
import json
import random
from datetime import date, timedelta
from pathlib import Path

random.seed(42)
TODAY = date(2026, 12, 1)

ROLES = [
    ("Backend Engineer", ["python", "fastapi", "postgresql", "docker", "rest", "aws"]),
    ("Senior Python Developer", ["python", "django", "postgresql", "redis", "docker", "ci/cd"]),
    ("Machine Learning Engineer", ["python", "pytorch", "machine learning", "mlops", "docker", "aws"]),
    ("Data Engineer", ["python", "sql", "spark", "airflow", "snowflake", "etl"]),
    ("Data Scientist", ["python", "pandas", "scikit-learn", "statistics", "sql", "machine learning"]),
    ("LLM / GenAI Engineer", ["python", "llm", "rag", "langchain", "prompt engineering", "ollama"]),
    ("Frontend Engineer", ["javascript", "typescript", "react", "html", "css", "redux"]),
    ("Angular Developer", ["angular", "typescript", "rxjs", "html", "css", "jest"]),
    ("Full Stack Engineer", ["typescript", "react", "node.js", "postgresql", "graphql", "docker"]),
    ("Java Backend Developer", ["java", "spring boot", "microservices", "kafka", "mysql", "kubernetes"]),
    ("DevOps Engineer", ["kubernetes", "terraform", "aws", "jenkins", "linux", "prometheus"]),
    ("Site Reliability Engineer", ["kubernetes", "linux", "python", "prometheus", "grafana", "sre"]),
    ("QA Automation Engineer", ["selenium", "pytest", "test automation", "cypress", "ci/cd", "python"]),
    ("Cloud Architect", ["aws", "azure", "terraform", "system design", "microservices", "security"]),
    ("Mobile Developer (Android)", ["kotlin", "android", "rest", "jest", "ci/cd", "agile"]),
    ("Golang Developer", ["golang", "grpc", "kubernetes", "postgresql", "microservices", "docker"]),
    ("Security Engineer", ["security", "owasp", "oauth", "python", "aws", "linux"]),
    ("Product Manager", ["product management", "agile", "jira", "stakeholder management", "sql", "a/b testing"]),
    ("UX Designer", ["figma", "accessibility", "html", "css", "agile", "design"]),
    ("Data Analyst", ["sql", "tableau", "excel", "power bi", "statistics", "data analysis"]),
]
COMPANIES = ["Northwind Labs", "Acme Cloud", "Helix Systems", "BlueOrbit", "Quanta Works", "Pixel & Pine",
             "Lumen Analytics", "Vertex Dynamics", "Nimbus AI", "Foundry9", "GreenLeaf Tech", "Orbital Health"]
LOCS = [("London, UK", False), ("Berlin, Germany", False), ("Pune, India", False), ("Bengaluru, India", False),
        ("New York, USA", False), ("Remote - Worldwide", True), ("Remote - Europe", True), ("Toronto, Canada", False),
        ("Remote - US", True), ("Amsterdam, Netherlands", False)]
TYPES = ["Full-time", "Full-time", "Full-time", "Contract", "Part-time"]
LEVELS = ["", "", "Senior ", "Lead ", "Junior "]

jobs = []
n = 0
for role, skills in ROLES:
    for _ in range(3):
        n += 1
        loc, remote = random.choice(LOCS)
        level = random.choice(LEVELS)
        chosen = random.sample(skills, k=random.randint(4, len(skills)))
        company = random.choice(COMPANIES)
        posted = None if n % 11 == 0 else (TODAY - timedelta(days=random.randint(0, 60))).isoformat()
        title = role if role.startswith("Senior") else level + role
        jobs.append({
            "id": f"local-{n:03d}",
            "title": title,
            "company": company,
            "location": loc,
            "remote": remote,
            "employment_type": random.choice(TYPES),
            "date_posted": posted,
            "description": (
                f"{company} is hiring a {title}. You will design, build and operate production systems with "
                f"{', '.join(chosen[:-1])} and {chosen[-1]}. We value clear communication, ownership and "
                f"pragmatic engineering. Collaborate with product, design and data teams in an agile environment."
            ),
            "skills": chosen,
            "url": f"https://example.com/jobs/local-{n:03d}",
            "source": "local",
        })

out = Path(__file__).resolve().parents[1] / "app" / "data" / "jobs.json"
out.write_text(json.dumps(jobs, indent=2), encoding="utf-8")
print(f"wrote {len(jobs)} jobs -> {out}")
