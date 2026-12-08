# Production review

The pinned notebook's `vx_narration_profile` and `_vx_wc_audio_for_segment` select rate and pause processing independently. `fh_blueprint` uses +16% / +4Hz but still runs the silence limiter. The existing private-upload gate requires a recorded 0.08 music gain; the setup override alone is not evidence of effective gain. Production activation remains opt-in pending native render receipts.
