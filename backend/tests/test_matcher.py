from backend.app.schemas import Job, ResumeProfile
from backend.app.services.matcher import ats_score, keyword_score
from backend.app.services.skills import extract_skills, parse_query


def job(**kw):
    base = dict(id="1", title="Backend Engineer", company="Acme", description="Build APIs", skills=["python", "fastapi", "kafka"])
    base.update(kw)
    return Job(**base)


def test_extract_skills_boundaries():
    s = extract_skills("Experienced with JavaScript, Java, C++ and Spring Boot. Go developer.")
    assert {"javascript", "java", "c++", "spring boot", "go"} <= set(s)
    assert "spring" not in s
    assert "java" not in extract_skills("only javascript here")


def test_parse_query():
    assert parse_query("python, fastapi dev") == ["python", "fastapi dev"]
    assert "machine learning" in parse_query("senior machine learning engineer")
    assert parse_query("") == []


def test_keyword_score_title_beats_description():
    t, _ = keyword_score(job(), ["backend"])
    d, _ = keyword_score(job(), ["apis"])
    assert t > d > 0


def test_ats_score_resume_overlap():
    prof = ResumeProfile(resume_id="r", titles=["backend engineer"], skills=["python", "fastapi"])
    score, matched, missing = ats_score(job(), prof, [])
    assert 0 < score <= 100 and "python" in matched and "kafka" in missing


def test_ats_score_without_resume_uses_keywords():
    score, matched, _ = ats_score(job(), None, ["python"])
    assert score > 0 and matched == ["python"]
