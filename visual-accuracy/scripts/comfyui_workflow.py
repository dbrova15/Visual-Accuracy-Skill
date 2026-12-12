"""Bind a supplied pose and design reference to a ComfyUI API workflow."""

from copy import deepcopy
from dataclasses import dataclass

from cli_support import InputError, parse_json
from sprite_profile import mapping, string

POSE_CONTROL_NODES = {"ControlNetApply", "ControlNetApplyAdvanced", "ControlNetApplySD3"}
POSE_FORMATS = ("openpose", "dwpose", "animal-pose")


@dataclass(frozen=True)
class Workflow:
    graph: dict
    pose: tuple
    design: tuple | None
    output_node: str
    pose_format: str

    def bind(self, pose_name, design_name=None):
        if (self.design is None) != (design_name is None):
            raise InputError("The design reference must match the workflow bindings")
        return bind_images(self.graph, ((self.pose, pose_name), (self.design, design_name)))


def bind_images(graph, replacements):
    updated = deepcopy(graph)
    for slot, name in replacements:
        if slot is not None:
            node, field = slot
            updated[node]["inputs"][field] = name
    return updated


def read_object(path):
    return mapping(parse_json(path.read_text(encoding="utf-8-sig")), path.name)


def read_slot(graph, data, name):
    slot = mapping(data.get(name), name)
    node = string(slot.get("node_id"), f"{name}.node_id")
    field = string(slot.get("input"), f"{name}.input")
    if node not in graph or not isinstance(graph[node]["inputs"].get(field), str):
        raise InputError(f"{name} must bind an existing string input of an API workflow node")
    return node, field


def upstream_nodes(graph, values):
    visited = set()
    pending = list(values)
    while pending:
        link = pending.pop()
        if (isinstance(link, list) and len(link) == 2 and isinstance(link[0], str)
                and type(link[1]) is int and link[0] in graph and link[0] not in visited):
            visited.add(link[0])
            pending.extend(graph[link[0]]["inputs"].values())
    return visited


def check_controlnet_route(graph, output, control, design):
    upstream = upstream_nodes(graph, graph[output]["inputs"].values())
    controllers = (
        node for node_id, node in graph.items()
        if node_id in upstream and node["class_type"] in POSE_CONTROL_NODES
    )
    if not any(control[0] in upstream_nodes(graph, [node["inputs"].get("image")]) for node in controllers):
        raise InputError("The control map must feed a supported ControlNet node upstream of the selected output")
    if design and design[0] not in upstream:
        raise InputError("The design reference is not connected to the selected output")


def read_graph(path):
    graph = read_object(path)
    for node_id, value in graph.items():
        node = mapping(value, node_id)
        string(node.get("class_type"), f"{node_id}.class_type")
        mapping(node.get("inputs"), f"{node_id}.inputs")
    return graph


def read_workflow(workflow_path, bindings_path, has_design):
    graph = read_graph(workflow_path)
    bindings = read_object(bindings_path)
    pose_format = bindings.get("pose_format", "openpose")
    if pose_format not in POSE_FORMATS:
        raise InputError("pose_format must be openpose, dwpose or animal-pose")
    pose = read_slot(graph, bindings, "pose")
    design = read_slot(graph, bindings, "design") if "design" in bindings else None
    output = string(bindings.get("output_node"), "output_node")
    if output not in graph or pose == design:
        raise InputError("Expected an existing output node and distinct image inputs")
    if (design is not None) != has_design:
        raise InputError("Provide --design-reference if and only if the bindings contain design")
    check_controlnet_route(graph, output, pose, design)
    return Workflow(graph, pose, design, output, pose_format)


def workflow_parameters(graph):
    fields = {"seed", "noise_seed", "ckpt_name", "control_net_name", "unet_name", "vae_name",
              "clip_name", "clip_name1", "clip_name2", "lora_name"}
    return {
        node_id: values for node_id, node in graph.items()
        if (values := {key: value for key, value in node["inputs"].items()
                       if key in fields and type(value) in (int, str)})
    }
