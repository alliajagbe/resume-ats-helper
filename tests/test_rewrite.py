from services.models import ResumeSection, SectionScore
from services.rewrite import RewriteClientConfig, generate_section_rewrite


def test_generate_section_rewrite_falls_back_without_api_key():
    rewrite = generate_section_rewrite(
        section=ResumeSection(
            key="experience",
            label="Experience",
            original_text="Built a Python ETL workflow to clean 5000 records and improve reporting accuracy by 45%",
        ),
        section_score=SectionScore(
            section_key="experience",
            section_label="Experience",
            score=62,
            opportunities=["Use stronger action verbs at the start of each bullet."],
        ),
        mode="generic",
        job_description=None,
        config=RewriteClientConfig(api_key=None),
    )
    assert rewrite.suggested_rewrite.startswith("•")
    assert rewrite.estimated_score_delta >= 0
    assert rewrite.projected_section_score >= 62
