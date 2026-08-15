"""S2 prompt modules: one per tier-routed section of a lesson.

Every SYSTEM_PROMPT here is a byte-stable constant assembled at import time,
so provider-side prompt caching and the local ContentCache both stay hot.
"""
