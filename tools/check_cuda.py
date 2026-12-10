# -*- coding: utf-8 -*-
"""Check that this venv has a working CUDA build of torch.

Usage: python tools\\check_cuda.py

Prints the torch/torchvision/torchaudio versions, the CUDA build and driver,
the visible GPUs, and runs one 2048x2048 matmul on the CPU and on the GPU so a
half-installed CUDA stack is caught before a training run starts.
Exit code 0 means CUDA works, 1 means it does not.
"""
import sys
import time

import torch


def main():
    print('python      %s' % sys.version.split()[0])
    print('torch       %s' % torch.__version__)
    try:
        import torchvision
        print('torchvision %s' % torchvision.__version__)
    except Exception as exc:                      # noqa: BLE001 - report, do not crash
        print('torchvision import failed: %s' % exc)
    try:
        import torchaudio
        print('torchaudio  %s' % torchaudio.__version__)
    except Exception as exc:                      # noqa: BLE001
        print('torchaudio  import failed: %s' % exc)

    print('cuda build  %s' % torch.version.cuda)
    print('available   %s' % torch.cuda.is_available())
    if not torch.cuda.is_available():
        print('!! no GPU visible: the installed torch is probably the CPU build,')
        print('   or the NVIDIA driver is missing. See README, "Dependencies and CUDA".')
        return 1

    n = torch.cuda.device_count()
    for i in range(n):
        p = torch.cuda.get_device_properties(i)
        print('gpu %d       %s  %.1f GB  sm_%d%d'
              % (i, p.name, p.total_memory / 2 ** 30, p.major, p.minor))

    size = 2048
    iters = 10
    a = torch.randn(size, size)
    b = torch.randn(size, size)

    def bench(fn):
        fn()                                    # warmup: allocates the CUDA context too
        t0 = time.perf_counter()
        for _ in range(iters):
            fn()
        return (time.perf_counter() - t0) / iters

    cpu = a @ b
    cpu_time = bench(lambda: a @ b)

    dev = torch.device('cuda')
    ga, gb = a.to(dev), b.to(dev)
    torch.cuda.synchronize()

    def gpu_matmul():
        out = ga @ gb
        torch.cuda.synchronize()
        return out

    gpu = gpu_matmul()
    gpu_time = bench(gpu_matmul)

    diff = (gpu.cpu() - cpu).abs().max().item()
    flops = 2.0 * size ** 3 / gpu_time
    print('matmul %dx%d x%d  cpu %.1f ms  gpu %.1f ms  speedup %.1fx  max diff %.2e'
          % (size, size, iters, cpu_time * 1e3, gpu_time * 1e3, cpu_time / gpu_time, diff))
    print('gpu throughput %.0f GFLOPS' % (flops / 1e9))
    if diff > 1e-2:
        print('!! cpu and gpu disagree; the CUDA build is not trustworthy')
        return 1
    print('ok')
    return 0


if __name__ == '__main__':
    sys.exit(main())
