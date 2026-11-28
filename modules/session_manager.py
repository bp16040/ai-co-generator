import uuid


def clear_session(session_state) -> None:
    """Clear current Streamlit session state and assign a new session identifier."""
    for key in list(session_state.keys()):
        del session_state[key]
    session_state["session_id"] = str(uuid.uuid4())
    session_state["result"] = None
