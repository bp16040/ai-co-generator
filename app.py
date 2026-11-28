import uuid

import pandas as pd
import streamlit as st

from modules.document_parser import extract_document
from modules.metadata_extractor import extract_metadata
from modules.unit_segmenter import detect_units
from modules.rag_engine import SessionRAG
from modules.co_generator import generate_cos
from modules.quality_checker import validate_output
from modules.export_manager import make_docx, make_xlsx, make_pdf
from modules.session_manager import clear_session


PROGRAMMES = [
    "MBA SHR", "MBA DSAI", "MBA BA", "MBA LSCM",
    "MBA AI for Business", "MBA Healthcare", "MBA Fintech", "MBA", "BFSI",
]

st.set_page_config(page_title="AI Course Outcome Generator", page_icon="🎓", layout="wide")

if "session_id" not in st.session_state:
    st.session_state.session_id = str(uuid.uuid4())
if "result" not in st.session_state:
    st.session_state.result = None

st.title("AI Course Outcome Generator")
st.caption("Upload a syllabus, select the programme, and generate five syllabus-grounded Course Outcomes.")

with st.sidebar:
    if st.button("Start a new session", use_container_width=True):
        clear_session(st.session_state)
        st.rerun()

uploaded = st.file_uploader(
    "Upload subject syllabus (PDF or DOCX)",
    type=["pdf", "docx"],
    accept_multiple_files=False,
)

if uploaded is not None:
    if st.button("Extract syllabus details", type="primary"):
        try:
            with st.spinner("Reading the syllabus and extracting course details..."):
                raw_text = extract_document(uploaded.getvalue(), uploaded.name)
                if len(raw_text.strip()) < 80:
                    st.error(
                        "Very little text could be extracted. This may be a scanned PDF. "
                        "Please upload a text-based PDF/DOCX or an OCR-processed file."
                    )
                    st.stop()

                metadata = extract_metadata(raw_text)
                units = detect_units(raw_text)

                st.session_state.raw_text = raw_text
                st.session_state.filename = uploaded.name
                st.session_state.metadata = metadata
                st.session_state.units = units
                st.session_state.result = None
                st.session_state.pop("final_metadata", None)
                st.session_state.pop("final_units", None)
                st.session_state.pop("validation", None)

        except Exception as exc:
            st.error(f"Syllabus extraction failed: {exc}")
            st.stop()

if "metadata" in st.session_state and "units" in st.session_state:
    md = st.session_state.metadata

    st.subheader("Course details extracted from the syllabus")
    subject = str(md.get("subject", "")).strip()
    course_code = str(md.get("course_code", "")).strip()

    detail_col1, detail_col2 = st.columns(2)
    with detail_col1:
        st.text_input(
            "Subject / Course name",
            value=subject or "Not identified in the file",
            disabled=True,
        )
    with detail_col2:
        st.text_input(
            "Course code",
            value=course_code or "Not identified in the file",
            disabled=True,
        )

    if not subject:
        st.warning(
            "The subject/course name could not be identified in the uploaded file. "
            "Please check that the syllabus clearly states the course or subject name."
        )
    if not course_code:
        st.info(
            "No course code was detected in the file. Generation can continue; "
            "the course code will remain blank in the exported reports."
        )

    detected_programme = str(md.get("programme", "")).strip()
    default_index = PROGRAMMES.index(detected_programme) + 1 if detected_programme in PROGRAMMES else 0
    programme = st.selectbox(
        "Select programme name",
        options=["Select programme"] + PROGRAMMES,
        index=default_index,
    )

    st.subheader("Syllabus units detected")
    edited_units = []
    for i, unit in enumerate(st.session_state.units[:3]):
        title = str(unit.get("title", f"Unit {i + 1}"))
        content = str(unit.get("content", "")).strip()
        with st.expander(title, expanded=False):
            if content:
                st.write(content)
            else:
                st.warning(
                    f"No content was detected for Unit {i + 1}. "
                    "Please upload a syllabus with clearly labelled unit sections."
                )
        edited_units.append({
            "unit_number": i + 1,
            "title": title,
            "content": content,
        })

    if st.button("Generate 5 Course Outcomes", type="primary", use_container_width=True):
        if programme == "Select programme":
            st.error("Please select the programme name.")
        elif not subject:
            st.error(
                "The subject/course name is missing from the uploaded syllabus. "
                "Please upload a file that clearly identifies the subject name."
            )
        elif len(edited_units) != 3 or any(not unit["content"] for unit in edited_units):
            st.error(
                "All three syllabus units must be detected before generating outcomes. "
                "Please check the uploaded file and its unit headings."
            )
        else:
            try:
                generation_metadata = {
                    "programme": programme,
                    "subject": subject,
                    "course_code": course_code,
                }
                with st.spinner("Building the temporary syllabus index and generating Course Outcomes..."):
                    rag = SessionRAG(st.session_state.session_id)
                    try:
                        rag.build(edited_units)
                        generated = generate_cos(generation_metadata, edited_units, rag)
                    finally:
                        rag.close()

                st.session_state.result = generated
                st.session_state.final_metadata = generation_metadata
                st.session_state.final_units = edited_units
                st.session_state.validation = validate_output(generated, edited_units)

            except Exception as exc:
                st.error(f"Course Outcome generation failed: {exc}")

if st.session_state.result:
    st.divider()
    st.subheader("Generated Course Outcomes")
    result = st.session_state.result
    final_metadata = st.session_state.final_metadata

    st.write(
        f"**Programme:** {final_metadata['programme']}  |  "
        f"**Subject:** {final_metadata['subject']}  |  "
        f"**Course code:** {final_metadata.get('course_code') or 'Not available'}"
    )

    for co in result.get("course_outcomes", []):
        st.markdown(f"**{co.get('co_id', '')} — {co.get('statement', '')}**")
        st.caption(
            f"Bloom level: {co.get('bt_level', '')} ({co.get('bt_category', '')}) | "
            f"Action verb: {co.get('action_verb', '')} | "
            f"Mapped units: {', '.join(map(str, co.get('mapped_units', [])))}"
        )

    st.subheader("CO–Unit mapping")
    rows = []
    for co in result.get("course_outcomes", []):
        mapped = co.get("mapped_units", [])
        rows.append({
            "CO": co.get("co_id"),
            "BT Level": co.get("bt_level"),
            "Unit 1": "✓" if 1 in mapped else "",
            "Unit 2": "✓" if 2 in mapped else "",
            "Unit 3": "✓" if 3 in mapped else "",
        })
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    st.subheader("Automated validation")
    validation = st.session_state.validation
    if validation["passed"]:
        st.success("All hard validation checks passed.")
    else:
        st.warning("Some validation checks require academic review.")
    for item in validation["checks"]:
        st.write(("✅ " if item["passed"] else "⚠️ ") + item["message"])

    if validation.get("warnings"):
        with st.expander("Additional academic review notes"):
            for warning in validation["warnings"]:
                st.write("• " + warning)

    st.subheader("Download outputs")
    meta = st.session_state.final_metadata
    col1, col2, col3 = st.columns(3)
    with col1:
        st.download_button(
            "Download Word", make_docx(meta, result, validation),
            file_name="Course_Outcomes.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            use_container_width=True,
        )
    with col2:
        st.download_button(
            "Download Excel", make_xlsx(meta, result, validation),
            file_name="Course_Outcomes.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
    with col3:
        st.download_button(
            "Download PDF", make_pdf(meta, result, validation),
            file_name="Course_Outcomes.pdf", mime="application/pdf",
            use_container_width=True,
        )

st.divider()
st.caption(
    "AI-generated outcomes are drafts. They should be reviewed and approved by the "
    "relevant course coordinator or Board of Studies before formal adoption."
)
