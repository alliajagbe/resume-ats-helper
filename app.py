from __future__ import annotations

import streamlit as st

from services.env import load_local_env
from services.models import ResumeAnalysis
from services.parsing import ResumeParsingError, extract_text_from_uploaded_file, parse_resume_sections
from services.rewrite import RewriteClientConfig, generate_section_rewrite
from services.scoring import score_resume


load_local_env()
st.set_page_config(page_title="Resume ATS Rewrite UI", layout="wide")


def run_analysis(uploaded_file, mode: str, job_description: str | None) -> ResumeAnalysis:
    raw_text = extract_text_from_uploaded_file(uploaded_file)
    parsed_resume = parse_resume_sections(raw_text)
    score = score_resume(parsed_resume, mode=mode, job_description=job_description)

    score_lookup = {section.section_key: section for section in score.section_scores}
    rewrites = [
        generate_section_rewrite(
            section=section,
            section_score=score_lookup[section.key],
            mode=mode,
            job_description=job_description,
        )
        for section in parsed_resume.sections
        if section.original_text.strip()
    ]
    return ResumeAnalysis(parsed_resume=parsed_resume, score=score, rewrites=rewrites)


def render_score_summary(analysis: ResumeAnalysis) -> None:
    score = analysis.score
    target_ratio = min(score.overall_score / score.target_score, 1.0)

    col1, col2, col3 = st.columns([1, 1, 2])
    col1.metric("Estimated ATS Readiness", f"{score.overall_score}/100")
    col2.metric("Target", f"{score.target_score}+")
    with col3:
        st.caption(score.summary)
        st.progress(target_ratio, text=f"Progress toward {score.target_score}+ target")

    if score.global_recommendations:
        st.markdown("**Top recommendations**")
        for recommendation in score.global_recommendations:
            st.write(f"- {recommendation}")


def render_section_rewrite(rewrite, section_score) -> None:
    with st.expander(f"{rewrite.section_name} · {section_score.score}/100 -> {rewrite.projected_section_score}/100", expanded=True):
        meta1, meta2 = st.columns([1, 3])
        meta1.metric("Estimated Gain", f"+{rewrite.estimated_score_delta}")
        meta2.caption(rewrite.why_it_improves_score)

        if section_score.matched_keywords:
            st.caption("Matched job keywords: " + ", ".join(section_score.matched_keywords))

        left, right = st.columns(2)
        with left:
            st.markdown("**Current section**")
            st.text_area(
                f"{rewrite.section_name} current",
                value=rewrite.original_text,
                height=220,
                disabled=True,
                key=f"current_{rewrite.section_name}",
                label_visibility="collapsed",
            )
            if section_score.opportunities:
                st.markdown("**What to improve**")
                for item in section_score.opportunities[:4]:
                    st.write(f"- {item}")

        with right:
            st.markdown("**Suggested rewrite**")
            st.code(rewrite.suggested_rewrite, language="markdown")
            st.caption("Use the copy icon in the code block to paste this version into your resume manually.")


def main() -> None:
    st.title("Resume ATS Rewrite UI")
    st.caption(
        "Upload a baseline resume, review section-by-section rewrite suggestions, and copy updates manually. "
        "This score is an estimate of ATS readiness, not a guarantee for any employer system."
    )

    with st.sidebar:
        st.subheader("Analysis Settings")
        mode_label = st.radio("Optimization mode", ["Generic ATS", "Job-specific ATS"], index=0)
        mode = "job_specific" if "Job-specific" in mode_label else "generic"
        job_description = st.text_area(
            "Target job description",
            height=220,
            placeholder="Paste the target role description here for stronger keyword alignment...",
        )
        config = RewriteClientConfig.from_env()
        if config.api_key:
            st.success(f"Hosted rewrite model configured: `{config.model_name}`")
            st.caption("Loaded from environment or local `.env` file.")
        else:
            st.info(
                "No hosted model key detected. The app will use a grounded local fallback rewrite generator until "
                "`ATS_MODEL_API_KEY` is configured in your shell or `.env` file."
            )

    uploaded_file = st.file_uploader("Upload resume (`DOCX` or `PDF`)", type=["docx", "pdf"])

    analyze_disabled = uploaded_file is None or (mode == "job_specific" and not job_description.strip())
    if mode == "job_specific" and not job_description.strip():
        st.warning("Paste a job description to run job-specific scoring and rewrite recommendations.")

    if st.button("Analyze Resume", type="primary", disabled=analyze_disabled):
        try:
            with st.spinner("Parsing resume, scoring sections, and drafting recommended rewrites..."):
                analysis = run_analysis(uploaded_file, mode=mode, job_description=job_description)
            st.session_state["analysis"] = analysis
        except ResumeParsingError as exc:
            st.error(str(exc))
        except Exception as exc:  # pragma: no cover - Streamlit UI safety net
            st.error(f"Something went wrong while analyzing the resume: {exc}")

    analysis: ResumeAnalysis | None = st.session_state.get("analysis")
    if not analysis:
        st.markdown("### What you’ll get")
        st.write("- An estimated ATS readiness score with section-level breakdowns")
        st.write("- Suggested rewrites for summary, education, skills, experience, projects, and notable mentions")
        st.write("- Clear explanations of why each rewrite should score better")
        return

    render_score_summary(analysis)
    st.divider()
    st.markdown("## Section Recommendations")

    score_lookup = {section.section_label: section for section in analysis.score.section_scores}
    for rewrite in analysis.rewrites:
        section_score = score_lookup[rewrite.section_name]
        render_section_rewrite(rewrite, section_score)


if __name__ == "__main__":
    main()
