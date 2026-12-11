# OpenAI ImageGen

1. Read and use the installed official `imagegen` skill. Resolve its location from the current skill catalog and discover the built-in tool in the current session. Use its native generate or edit route. Apply its current rules for image attachment, transparency, saving and supported inputs.
2. Use the visual specification to build the effective prompt. Mark each input as an edit target, design reference, pose/geometry reference or supporting input. View local edit targets before editing and pass only the authorized inputs using the tool's supported reference mechanism.
3. Generate or edit one candidate for the asset, then inspect the actual returned bitmap. A generator description or successful tool call provides no visual evidence by itself. Follow the Visual Accuracy candidate loop. A targeted prompt constrains intent even when the built-in tool has no explicit mask facility.
4. Save the selected candidate to its authorized project path or present it in chat for preview-only work. Use a new filename if the destination exists and the user has not authorized replacement. Record the effective prompt, reference roles, provider, and selected result.
5. If the built-in tool is unavailable, continue applicable review, specification, or correction-prompt work. Report a blocked operation when generation or editing cannot proceed. Use the official fallback CLI/API only with explicit authorization and its documented setup. Do not install services or transmit local files to another provider on the user's behalf without authorization.

This integration is an agent workflow. It uses the official skill and native tool provided by the session. It requires no API key for the built-in route.
