def clear_session(session_state) -> None:
    """Clear uploads, subject drafts, and results from the current browser session."""
    for key in list(session_state):
        del session_state[key]
