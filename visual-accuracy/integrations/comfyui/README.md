# ComfyUI extension

This directory documents the Phase 3 extension point. The MVP uses ImageGen.

A future adapter can map a visual specification and authorized reference files to a user-supplied compatible workflow on a local ComfyUI server. Match node types and model names to that workflow. Route pose work through available OpenPose, DWPose or Animal Pose nodes, geometry through depth, Canny, lineart or segmentation, and localized edits through inpainting. Submit through the server API, poll the job with a bounded wait, and return the resulting raster for visual review. Preserve the effective workflow, seed and model identifiers when available. Model installation and downloads are user-controlled.
