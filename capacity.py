"""Bound overlapping corpus calculations within the single app process."""
import base64
from contextlib import contextmanager
from pathlib import Path
from threading import BoundedSemaphore

import streamlit as st

from i18n import N_, tr

# A module global survives Streamlit script reruns and is shared by sessions.
# Keep this outside cache_resource: clearing caches must not create a second gate.
_calculation_slot = BoundedSemaphore(1)
# Warm page runs take well under a second, so a queue of visitors clears in a
# few seconds; only a much longer wait falls back to the manual retry button.
QUEUE_TIMEOUT_SECONDS = 30
# The same green loader as the sister GALAPAGOS annotation app.
LOADER_PATH = Path(__file__).parent / "assets" / "loader_green.gif"
# Shown with tr() (module constants are evaluated once for every session).
QUEUE_MESSAGE = N_(
    "Hai moitas visitas neste momento. "
    "A túa consulta está na cola: agarda uns segundos, por favor."
)


def render_queue_notice(container) -> None:
    """Show the loader and message after a short delay, so brief waits do not flash."""
    loader = base64.b64encode(LOADER_PATH.read_bytes()).decode("ascii")
    container.html(
        f"""
        <style>
          @keyframes galapavis-queue-appear {{ to {{ opacity: 1; }} }}
          .galapavis-queue {{
            display: flex;
            align-items: center;
            gap: 0.75rem;
            padding: 0.75rem 1rem;
            border: 1px solid #88cfa1;
            border-radius: 0.5rem;
            background: #edf8f2;
            color: #2c2c2c;
            opacity: 0;
            animation: galapavis-queue-appear 0.2s ease-in 0.5s forwards;
          }}
          .galapavis-queue img {{ width: 40px; height: 40px; flex: none; }}
        </style>
        <div class="galapavis-queue" role="status">
          <img src="data:image/gif;base64,{loader}" alt="">
          <span>{tr(QUEUE_MESSAGE)}</span>
        </div>
        """
    )


@contextmanager
def calculation_slot():
    """Queue excess work briefly; always release on stop, rerun or failure."""
    acquired = _calculation_slot.acquire(blocking=False)
    # Every st.* call can raise Streamlit's rerun or stop exception, e.g. when a
    # queued visitor clicks or leaves while waiting. The release must therefore
    # cover every call made after the slot may have been taken, not only the
    # yield; otherwise the slot leaks and all later visitors wait forever.
    try:
        if not acquired:
            notice = st.empty()
            render_queue_notice(notice)
            acquired = _calculation_slot.acquire(timeout=QUEUE_TIMEOUT_SECONDS)
            notice.empty()
        if not acquired:
            st.info(
                tr(
                    "A aplicación está a procesar outra consulta. "
                    "Agarda uns segundos e preme «Tentar de novo»."
                )
            )
            st.button(tr("Tentar de novo"), key="capacity_retry")
            st.stop()
        yield
    finally:
        if acquired:
            _calculation_slot.release()
