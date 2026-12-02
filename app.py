import hashlib
import uuid

import pandas as pd
import streamlit as st

from modules.gemini import GeminiError, require_client, test_connection
from modules.document_parser import extract_document
from modules.metadata_extractor import extract_metadata
from modules.unit_segmenter import detect_units
from modules.rag_engine import SessionRAG
from modules.co_generator import generate_cos
from modules.quality_checker import validate_output
from modules.export_manager import make_docx, make_xlsx, make_pdf
from modules.session_manager import clear_session


st.set_page_config(page_title="AI Course Outcome Generator", page_icon="🎓", layout="wide")
sessions = st.session_state.setdefault("subjects", {})
st.title("AI Course Outcome Generator")
st.caption("Upload a syllabus, review its details, and generate five syllabus-grounded Course Outcomes.")

with st.sidebar:
    if st.button("Test Gemini connection", use_container_width=True):
        with st.spinner("Checking Gemini..."):
            try:
                embedding_warning = test_connection()
            except GeminiError as exc:
                st.error(str(exc))
            else:
                st.success("Gemini generation is available.")
                if embedding_warning:
                    st.warning(f"{embedding_warning} Syllabus retrieval can use keyword matching.")
                else:
                    st.success("Gemini embeddings are available.")
    if st.button("Start a new session", use_container_width=True):
        uploader_version = st.session_state.get("uploader_version", 0) + 1
        clear_session(st.session_state)
        st.session_state.uploader_version = uploader_version
        st.rerun()

uploaded = st.file_uploader(
    "Upload subject syllabus (PDF or DOCX)",
    type=["pdf", "docx"],
    key=f"syllabus_{st.session_state.get('uploader_version', 0)}",
)
current = None
if uploaded is not None:
    file_bytes = uploaded.getvalue()
    upload_id = (uploaded.name, hashlib.sha256(file_bytes).hexdigest())
    current = sessions.get(upload_id)
    if current is None and st.button("Extract syllabus details", type="primary"):
        try:
            with st.spinner("Reading the syllabus and extracting course details..."):
                raw_text = extract_document(file_bytes, uploaded.name)
                if not raw_text.strip():
                    st.error("No selectable syllabus text was found. Use a text-based or OCR-processed file.")
                    st.stop()
                metadata = extract_metadata(raw_text)
                units = detect_units(raw_text)
                draft = {
                    "subject": metadata["subject"],
                    "course_code": metadata["course_code"],
                }
                for number, unit in enumerate(units, start=1):
                    draft[f"title_{number}"] = unit["title"]
                    draft[f"content_{number}"] = unit["content"]
                current = {"id": uuid.uuid4().hex, "draft": draft, "result": None}
                sessions[upload_id] = current
        except Exception:
            st.error("Syllabus extraction failed. Check that the file opens and is not password-protected.")

if current is not None:
    draft = current["draft"]

    def edit(widget, label, field, **kwargs):
        key = f"{current['id']}_{field}"

        def save():
            draft[field] = st.session_state[key]

        if key not in st.session_state:
            st.session_state[key] = draft[field]
        return widget(label, key=key, on_change=save, **kwargs).strip()

    st.subheader("Course details")
    detail_col1, detail_col2 = st.columns(2)
    with detail_col1:
        subject = edit(st.text_input, "Subject name", "subject")
    with detail_col2:
        course_code = edit(st.text_input, "Course code (optional)", "course_code")

    st.subheader("Syllabus units")
    edited_units = []
    for number in range(1, 4):
        with st.expander(f"Unit {number}", expanded=True):
            title = edit(st.text_input, f"Unit {number} title", f"title_{number}")
            content = edit(st.text_area, f"Unit {number} content", f"content_{number}", height=130)
        edited_units.append({
            "unit_number": number,
            "title": title or f"Unit {number}",
            "content": content,
        })

    generation_metadata = {"subject": subject, "course_code": course_code}
    if st.button("Generate 5 Course Outcomes", type="primary", use_container_width=True):
        if not subject:
            st.error("Enter a subject name.")
        elif any(not unit["content"] for unit in edited_units):
            st.error("Enter syllabus content for all three units.")
        else:
            try:
                with st.spinner("Building the syllabus index and generating Course Outcomes..."):
                    client = require_client()
                    rag = SessionRAG(current["id"], client)
                    try:
                        rag.build(edited_units)
                        generated = generate_cos(generation_metadata, edited_units, rag)
                    finally:
                        rag.close()
                current["result"] = {
                    "outcomes": generated,
                    "metadata": generation_metadata,
                    "units": edited_units,
                    "validation": validate_output(generated, edited_units),
                }
            except (GeminiError, ValueError) as exc:
                st.error(str(exc))

saved = current["result"] if current else None
if saved:
    st.divider()
    st.subheader("Generated Course Outcomes")
    result = saved["outcomes"]
    final_metadata = saved["metadata"]
    if final_metadata != generation_metadata or saved["units"] != edited_units:
        st.info("These outcomes and downloads use your last generated version. Generate again to apply your edits.")

    st.write(
        f"**Subject:** {final_metadata['subject']}  |  "
        f"**Course code:** {final_metadata['course_code'] or 'Not provided'}"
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
    validation = saved["validation"]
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
    meta = final_metadata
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
