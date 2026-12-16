"""Storage management: Trash (recycle bin), safe deletion, storage accounting and clean-up review.

Everything here works inside the configured storage root. Files are moved into DATA_DIR/trash before anything is
destroyed; permanent deletion is a separate, explicitly confirmed step.
"""
