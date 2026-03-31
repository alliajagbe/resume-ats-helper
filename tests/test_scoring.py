from services.models import ParsedResume, ResumeSection
from services.scoring import score_resume, score_section


def test_score_section_rewards_metrics_and_bullets():
    section = ResumeSection(
        key="experience",
        label="Experience",
        original_text="• Built a fraud model that reduced losses by 15%.\n• Developed dashboards used by 4 teams.",
    )
    score = score_section(section, mode="generic", job_keywords=[])
    assert score.score >= 70
    assert any("measurable" in item.lower() for item in score.strengths)


def test_job_specific_scoring_tracks_keyword_alignment():
    parsed = ParsedResume(
        raw_text="",
        header_text="",
        sections=[
            ResumeSection(
                key="summary",
                label="Summary",
                original_text="Data scientist with experience in fraud analytics, SQL, Python, and stakeholder reporting.",
            )
        ],
    )
    generic_score = score_resume(parsed, mode="generic")
    targeted_score = score_resume(
        parsed,
        mode="job_specific",
        job_description="Seeking a data scientist with Python, SQL, fraud analytics, machine learning, and reporting skills.",
    )
    assert targeted_score.section_scores[0].score >= generic_score.section_scores[0].score
    assert "fraud" in targeted_score.section_scores[0].matched_keywords
