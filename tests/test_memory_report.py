from atelier.server import parse_memory

FULL = """\
0.00.159.950 I common_params_fit_impl: projected to use 2910 MiB of device memory vs. 17989 MiB of free device memory
0.00.255.416 I load_tensors: offloaded 29/29 layers to GPU
0.00.255.420 I load_tensors:      Vulkan0 model buffer size =  1050.43 MiB
0.00.255.420 I load_tensors:  Vulkan_Host model buffer size =   243.43 MiB
0.00.750.967 I llama_kv_cache:    Vulkan0 KV buffer size =  1792.00 MiB
0.00.805.340 I sched_reserve:    Vulkan0 compute buffer size =    68.26 MiB
"""

SPLIT = """\
load_tensors: offloaded 20/37 layers to GPU
load_tensors:      Vulkan0 model buffer size =  2700.00 MiB
load_tensors:   CPU_Mapped model buffer size =  2300.00 MiB
llama_kv_cache:    Vulkan0 KV buffer size =  1300.00 MiB
llama_kv_cache:        CPU KV buffer size =  1000.00 MiB
"""


def test_full_offload():
    m = parse_memory(FULL)
    assert (m["layers_gpu"], m["layers_total"]) == (29, 29)
    assert m["model_gpu_mb"] == 1050.4 and m["model_cpu_mb"] == 243.4 and m["kv_gpu_mb"] == 1792.0
    assert m["projected_mb"] == 2910 and not m["split"]


def test_split():
    m = parse_memory(SPLIT)
    assert m["split"] and m["layers_gpu"] == 20 and m["kv_cpu_mb"] == 1000.0


def test_nothing():
    assert parse_memory("server listening") is None


def test_guess_ahead_only_with_our_own_engine():
    from atelier.llamacpp import builds
    from atelier.server import guess_ahead

    assert guess_ahead(f"/data/llama.cpp/{builds()['tag']}-vulkan/llama-server") == ["--spec-type", "ngram-simple"]
    assert guess_ahead("/usr/bin/llama-server") == []
