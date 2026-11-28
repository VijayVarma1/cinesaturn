"""Phase 11.1: the feasibility tool checks its ComfyUI graphs before queueing anything."""

from tools.video_feasibility import check_and_fill, lipsync_graph, motion_graph


def object_info(models, missing=()):
    def combo(values, new_style=False):
        return ["COMBO", {"options": list(values)}] if new_style else [list(values), {}]
    info = {}
    for graph in (motion_graph(), lipsync_graph()):
        for node in graph.values():
            spec = {}
            for name, value in node["inputs"].items():
                if isinstance(value, list):
                    spec[name] = ["LINK", {}]
                elif isinstance(value, str) and value.endswith(".safetensors"):
                    spec[name] = combo(models, new_style=node["class_type"] == "UNETLoader")
                elif isinstance(value, str) and value.startswith("cf_feas"):
                    spec[name] = combo(["cf_feas_motion.png", "cf_feas_face.png", "cf_feas_line.wav"])
                else:
                    spec[name] = ["STRING" if isinstance(value, str) else "FLOAT", {"default": value}]
            info.setdefault(node["class_type"], {"input": {"required": {}}})["input"]["required"].update(spec)
    info["CreateVideo"]["input"]["required"]["codec"] = [["auto", "h264"], {}]      # a widget the graph leaves out
    info["CreateVideo"]["input"]["optional"] = {"audio": info["CreateVideo"]["input"]["required"].pop("audio")}
    for name in missing:
        info.pop(name)
    return info


ALL = ["wan2.2_ti2v_5B_fp16.safetensors", "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "wan2.2_vae.safetensors",
       "wan2.2_s2v_14B_fp8_scaled.safetensors", "wan_2.1_vae.safetensors", "wav2vec2_large_english_fp16.safetensors",
       "wan2.2_t2v_lightx2v_4steps_lora_v1.1_high_noise.safetensors"]


def test_ready_graphs_pass_and_missing_widgets_get_comfyui_defaults():
    g = motion_graph()
    assert check_and_fill(g, object_info(ALL)) == []
    assert g["11"]["inputs"]["codec"] == "auto"


def test_missing_model_file_and_missing_node_are_reported_clearly():
    problems = check_and_fill(lipsync_graph(), object_info([m for m in ALL if "s2v" not in m],
                                                           missing=["WanSoundImageToVideo"]))
    text = " ".join(problems)
    assert "wan2.2_s2v_14B_fp8_scaled.safetensors" in text and "download-video-models.ps1" in text
    assert "no 'WanSoundImageToVideo' node" in text
