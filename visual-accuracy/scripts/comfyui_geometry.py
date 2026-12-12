"""Bind geometry guides and check that masked workflows preserve protected pixels."""

from dataclasses import dataclass

from cli_support import InputError
from comfyui_workflow import bind_images, check_controlnet_route, read_graph, read_object, read_slot, upstream_nodes
from raster import load_raster
from sprite_profile import integer, string

CONTROLNET_MODES = ("depth", "canny", "lineart")
MASK_MODES = ("segmentation", "inpainting")


@dataclass(frozen=True)
class GeometryWorkflow:
    graph: dict
    mode: str
    control: tuple
    reference: tuple
    output_node: str
    segment_color: int | None

    def bind(self, control_name, source_name):
        return bind_images(self.graph, ((self.control, control_name), (self.reference, source_name)))


def read_geometry_workflow(workflow_path, bindings_path):
    graph = read_graph(workflow_path)
    bindings = read_object(bindings_path)
    mode = bindings.get("geometry_mode")
    if mode not in CONTROLNET_MODES + MASK_MODES:
        raise InputError("geometry_mode must be depth, canny, lineart, segmentation or inpainting")
    control = read_slot(graph, bindings, "control")
    reference = read_slot(graph, bindings, "reference")
    output = string(bindings.get("output_node"), "output_node")
    if output not in graph or control[0] == reference[0]:
        raise InputError("Expected an existing output and distinct control and reference nodes")
    if mode in CONTROLNET_MODES:
        check_controlnet_route(graph, output, control, reference)
    upstream = upstream_nodes(graph, graph[output]["inputs"].values())
    if control[0] not in upstream or reference[0] not in upstream:
        raise InputError("Both input images must feed the selected output")
    color = None
    if mode == "segmentation":
        selector = string(bindings.get("selector_node"), "selector_node")
        node = graph.get(selector)
        if selector not in upstream or not node or node["class_type"] != "ImageColorToMask":
            raise InputError("A connected ImageColorToMask selector is required")
        if control[0] not in upstream_nodes(graph, [node["inputs"].get("image")]):
            raise InputError("The segmentation map must feed the color selector")
        color = integer(node["inputs"].get("color"), "segment color", minimum=0)
        if color > 0xffffff:
            raise InputError("Segment color must be an RGB integer")
    return GeometryWorkflow(graph, mode, control, reference, output, color)


def editable_mask(control, mode, color):
    from PIL import ImageChops

    red, green, blue, _ = control.split()
    if mode == "inpainting":
        if (ImageChops.difference(red, green).getbbox() or ImageChops.difference(red, blue).getbbox()
                or any(red.histogram()[1:255])):
            raise InputError("Inpainting requires a black-and-white PNG mask")
        mask = red
    else:
        colors = ((color >> 16) & 255, (color >> 8) & 255, color & 255)
        selected = [band.point([255 if i == value else 0 for i in range(256)])
                    for band, value in zip((red, green, blue), colors)]
        mask = ImageChops.multiply(ImageChops.multiply(*selected[:2]), selected[2])
    if mask.getextrema() != (0, 255):
        raise InputError("The edit mask must contain both editable and protected pixels")
    return mask


def changed_pixels(reference, candidate, mask):
    from PIL import ImageChops

    red, green, blue, alpha = ImageChops.difference(reference, candidate).split()
    delta = ImageChops.lighter(ImageChops.lighter(red, green), ImageChops.lighter(blue, alpha))
    changed = delta.point([0]+[255]*255)
    inside = ImageChops.multiply(changed, mask).histogram()[255]
    outside = changed.histogram()[255] - inside
    return {
        "editable_pixels": mask.histogram()[255],
        "changed_inside_px": inside,
        "changed_outside_px": outside,
        "protected_rgba_identical": outside == 0,
    }


@dataclass(frozen=True)
class GeometryReference:
    reference_info: dict
    reference_cell: object
    control_sha256: str
    mask: object | None

    def check(self, metadata, candidate):
        issues = []
        if metadata["frame_count"] != 1:
            issues.append("Expected one PNG frame")
        if candidate.size != self.reference_cell.size:
            issues.append("Output dimensions differ from the registered reference")
        result = {"metadata": metadata, "issues": issues, "visual_geometry": "NOT_VERIFIED"}
        if self.mask is not None and not issues:
            audit = changed_pixels(self.reference_cell, candidate, self.mask)
            result["mask"] = audit
            if audit["changed_outside_px"]:
                issues.append("Decoded RGBA pixels changed outside the editable mask")
            if not audit["changed_inside_px"]:
                issues.append("No decoded RGBA pixels changed inside the editable mask")
        result["ok"] = not issues
        return result


def prepare_geometry_reference(reference_path, control_path, workflow):
    metadata, reference = load_raster(reference_path)
    control_info, control = load_raster(control_path)
    if metadata["frame_count"] != 1 or metadata["format"] not in ("PNG", "JPEG"):
        raise InputError("Provide a single PNG or JPEG as the registered reference")
    if (control_info["format"] != "PNG" or control_info["frame_count"] != 1
            or control_info["alpha_min"] != 255 or control.size != reference.size):
        raise InputError("Provide one opaque PNG map with the same dimensions as the reference")
    mask = None
    if workflow.mode in MASK_MODES:
        mask = editable_mask(control, workflow.mode, workflow.segment_color)
    elif not control.convert("RGB").getbbox():
        raise InputError("The geometry map is empty")
    info = {"path": str(reference_path.resolve()), "sha256": metadata["sha256"], "size_px": metadata["size_px"]}
    return GeometryReference(info, reference, control_info["sha256"], mask)
