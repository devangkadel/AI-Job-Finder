"""Skill vocabulary + helpers used for deterministic (non-LLM) matching and as an LLM fallback."""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Dict, List, Pattern

_SKILL_LIST = """
python, java, javascript, typescript, golang, rust, c++, c#, ruby, php, swift, kotlin, scala, sql, nosql, bash,
react, angular, vue, svelte, next.js, node.js, express, django, flask, fastapi, spring boot, spring, .net, asp.net,
rails, laravel, html, css, sass, tailwind, redux, graphql, rest, grpc, websocket,
postgresql, mysql, sqlite, mongodb, redis, elasticsearch, cassandra, dynamodb, snowflake, bigquery, redshift, oracle,
aws, azure, gcp, docker, kubernetes, terraform, ansible, jenkins, github actions, gitlab ci, ci/cd, helm, prometheus,
grafana, linux, kafka, rabbitmq, spark, hadoop, airflow, dbt, etl, data pipelines,
machine learning, deep learning, nlp, computer vision, llm, rag, prompt engineering, pytorch, tensorflow,
scikit-learn, pandas, numpy, mlops, langchain, hugging face, ollama, openai,
selenium, cypress, playwright, pytest, junit, jest, test automation, tdd, unit testing,
microservices, system design, distributed systems, agile, scrum, kanban, jira, devops, sre, owasp, oauth,
android, ios, flutter, react native, data analysis, data science, tableau, power bi, excel, statistics, a/b testing,
product management, project management, stakeholder management, leadership, mentoring,
figma, accessibility, salesforce, servicenow
"""

# Too short / ambiguous to match as bare words; only counted with an explicit programming-context phrase.
_AMBIGUOUS_CONTEXT = {
    "go": r"\bgolang\b|\bgo\s+(?:developer|programming|language|lang)\b",
    "r": r"\br\s+(?:programming|language|studio)\b|\bggplot",
    "c": r"\bc\s+(?:programming|language)\b",
}


@lru_cache
def vocabulary() -> List[str]:
    skills = [s.strip() for s in _SKILL_LIST.replace("\n", " ").split(",") if s.strip()]
    return sorted(set(skills), key=len, reverse=True)  # longest first: "spring boot" before "spring"


@lru_cache(maxsize=4096)
def term_pattern(term: str) -> Pattern[str]:
    return re.compile(r"(?<![\w+#.])" + re.escape(term.lower()) + r"(?![\w+#]|\.\w)", re.I)


def contains(text: str, term: str) -> bool:
    return bool(term_pattern(term).search(text))


def extract_skills(text: str) -> List[str]:
    low = (text or "").lower()
    found = [s for s in vocabulary() if contains(low, s)]
    for skill, pat in _AMBIGUOUS_CONTEXT.items():
        if re.search(pat, low):
            found.append(skill)
    # drop "spring" when "spring boot" was also found
    return [f for f in found if not any(f != o and f in o.split() for o in found)]


_TITLE_NOISE = {"senior", "junior", "lead", "principal", "staff", "sr", "jr", "ii", "iii", "i", "remote", "the", "a", "of", "and"}


def title_tokens(title: str) -> set:
    return {t for t in re.findall(r"[a-z+#.]+", title.lower()) if t not in _TITLE_NOISE and len(t) > 1}


STOPWORDS = {
    "a", "an", "the", "and", "or", "for", "in", "of", "to", "with", "at", "on", "jobs", "job", "role", "roles",
    "position", "positions", "hiring", "work", "looking", "need", "who", "is", "are", "i", "me", "my",
}


def parse_query(query: str) -> List[str]:
    """'senior python, fastapi' -> ['senior python', 'fastapi'];  'python fastapi' -> ['python', 'fastapi']."""
    if not query:
        return []
    q = query.lower().strip()
    parts = [p.strip() for p in re.split(r"[,;\n|]+", q) if p.strip()]
    if len(parts) == 1:
        parts = [t for t in re.findall(r"[\w+#./-]+", parts[0]) if t not in STOPWORDS]
        # re-join known multi-word skills ("machine learning")
        joined = " ".join(parts)
        for skill in vocabulary():
            if " " in skill and skill in joined:
                for w in skill.split():
                    if w in parts:
                        parts.remove(w)
                parts.append(skill)
    seen, out = set(), []
    for p in parts:
        if p and p not in seen:
            seen.add(p)
            out.append(p)
    return out[:12]
