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
    "MBA AI for Business", "MBA Healthcare", "MBA Fintech", "MBA", "BFSI"
]

st.set_page_config(page_title="AI Course Outcome Generator", page_icon="🎓", layout="wide")

if "session_id" not in st.session_state:
    import uuid
    st.session_state.session_id = str(uuid.uuid4())
if "result" not in st.session_state:
    st.session_state.result = None

st.title("AI Course Outcome Generator")
st.caption("Syllabus-grounded, session-isolated RAG application | Google Gemini")

with st.sidebar:
    st.header("Academic settings")
    st.write("**Programmes**")
    st.write(", ".join(PROGRAMMES))
    st.info("Each upload is processed in an independent temporary session. Syllabus content is not added to a shared knowledge base.")
    if st.button("Start a new session", use_container_width=True):
        clear_session(st.session_state)
        st.rerun()

st.markdown("Upload one subject syllabus in PDF or DOCX format. The application will extract metadata, let you verify the units, and then generate five Course Outcomes.")

uploaded = st.file_uploader("Upload syllabus", type=["pdf", "docx"], accept_multiple_files=False)

if uploaded:
    if st.button("Extract syllabus details", type="primary"):
        try:
            with st.spinner("Reading the document and extracting academic details..."):
                raw_text = extract_document(uploaded.getvalue(), uploaded.name)
                if len(raw_text.strip()) < 80:
                    st.error("Very little text was extracted. The file may be scanned or image-only. Please upload a text-based PDF/DOCX or an OCR-processed version.")
                    st.stop()
                st.session_state.raw_text = raw_text
                st.session_state.filename = uploaded.name
                st.session_state.metadata = extract_metadata(raw_text)
                st.session_state.units = detect_units(raw_text)
                st.session_state.result = None
        except Exception as e:
            st.error(f"Extraction failed: {e}")
            st.stop()

if "metadata" in st.session_state and "units" in st.session_state:
    st.divider()
    st.subheader("1. Verify extracted metadata")
    md = st.session_state.metadata
    c1, c2 = st.columns(2)
    with c1:
        default_program = md.get("programme", "")
        options = ["Select programme"] + PROGRAMMES + ["Other / enter manually"]
        idx = options.index(default_program) if default_program in options else 0
        selected_program = st.selectbox("Programme", options, index=idx)
        if selected_program == "Other / enter manually":
            programme = st.text_input("Enter programme name", value=default_program if default_program not in PROGRAMMES else "")
        elif selected_program == "Select programme":
            programme = st.text_input("Programme (if not identified in document)", value=default_program)
        else:
            programme = selected_program
        subject = st.text_input("Subject name", value=md.get("subject", ""))
        course_code = st.text_input("Course code", value=md.get("course_code", ""))
    with c2:
        semester = st.text_input("Semester", value=md.get("semester", ""))
        academic_year = st.text_input("Academic year / batch", value=md.get("academic_year", ""))
        course_objectives = st.text_area("Course objectives (if present)", value=md.get("course_objectives", ""), height=110)
        course_description = st.text_area("Course description (if present)", value=md.get("course_description", ""), height=110)

    st.subheader("2. Verify unit-wise syllabus segmentation")
    st.caption("Review and correct the extracted content. Do not proceed until each unit contains the correct syllabus topics.")
    units = st.session_state.units
    edited_units = []
    for i in range(3):
        unit = units[i] if i < len(units) else {"title": f"Unit {i+1}", "content": ""}
        with st.expander(f"Unit {i+1}: {unit.get('title', f'Unit {i+1}')}", expanded=True):
            title = st.text_input(f"Unit {i+1} title", value=unit.get("title", f"Unit {i+1}"), key=f"utitle_{i}")
            content = st.text_area(f"Unit {i+1} syllabus content", value=unit.get("content", ""), height=180, key=f"ucontent_{i}")
            edited_units.append({"unit_number": i+1, "title": title, "content": content})

    if st.button("Confirm syllabus and generate 5 COs", type="primary", use_container_width=True):
        if not programme.strip() or not subject.strip():
            st.error("Please verify the programme and subject name.")
        elif any(not u["content"].strip() for u in edited_units):
            st.error("All three units must contain syllabus content. Correct the segmentation before generating COs.")
        else:
            try:
                with st.spinner("Building the temporary subject-specific retrieval index and generating Course Outcomes..."):
                    metadata = {
                        "programme": programme.strip(), "subject": subject.strip(),
                        "course_code": course_code.strip(), "semester": semester.strip(),
                        "academic_year": academic_year.strip(),
                        "course_objectives": course_objectives.strip(),
                        "course_description": course_description.strip()
                    }
                    rag = SessionRAG(st.session_state.session_id)
                    rag.build(edited_units)
                    st.session_state.result = generate_cos(metadata, edited_units, rag)
                    st.session_state.final_metadata = metadata
                    st.session_state.final_units = edited_units
                    st.session_state.validation = validate_output(st.session_state.result, edited_units)
                    rag.close()
            except Exception as e:
                st.error(f"Generation failed: {e}")

if st.session_state.result:
    st.divider()
    st.subheader("3. Generated Course Outcomes")
    result = st.session_state.result
    st.write(f"**Programme:** {st.session_state.final_metadata['programme']}  |  **Subject:** {st.session_state.final_metadata['subject']}")
    for co in result.get("course_outcomes", []):
        st.markdown(f"**{co.get('co_id','')} — {co.get('statement','')}**")
        st.caption(f"Dominant BT: {co.get('bt_level','')} ({co.get('bt_category','')}) | Action verb: {co.get('action_verb','')} | Units: {', '.join(map(str, co.get('mapped_units', [])))}")
    st.subheader("4. CO–Unit mapping")
    import pandas as pd
    rows = []
    for co in result.get("course_outcomes", []):
        rows.append({"CO": co.get("co_id"), "BT Level": co.get("bt_level"), "Unit 1": "✓" if 1 in co.get("mapped_units", []) else "", "Unit 2": "✓" if 2 in co.get("mapped_units", []) else "", "Unit 3": "✓" if 3 in co.get("mapped_units", []) else ""})
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    st.subheader("5. Automated validation")
    validation = st.session_state.validation
    if validation["passed"]:
        st.success("All hard validation checks passed.")
    else:
        st.warning("Some validation checks require attention. Review the findings before adopting the COs.")
    for item in validation["checks"]:
        st.write(("✅ " if item["passed"] else "⚠️ ") + item["message"])
    if validation.get("warnings"):
        with st.expander("Additional academic review notes"):
            for w in validation["warnings"]:
                st.write("• " + w)

    st.subheader("6. Download outputs")
    meta = st.session_state.final_metadata
    units = st.session_state.final_units
    col1, col2, col3 = st.columns(3)
    with col1:
        st.download_button("Download Word", make_docx(meta, result, validation), file_name="Course_Outcomes.docx", mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document", use_container_width=True)
    with col2:
        st.download_button("Download Excel", make_xlsx(meta, result, validation), file_name="Course_Outcomes.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True)
    with col3:
        st.download_button("Download PDF", make_pdf(meta, result, validation), file_name="Course_Outcomes.pdf", mime="application/pdf", use_container_width=True)

st.divider()
st.caption("Academic review remains necessary. AI-generated outcomes are drafts and should be approved by the relevant course coordinator / Board of Studies before formal adoption.")
