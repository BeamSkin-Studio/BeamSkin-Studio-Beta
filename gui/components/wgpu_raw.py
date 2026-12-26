from __future__ import annotations

FEATURES = ("texture-binding-array", "sampled-texture-and-storage-buffer-array-non-uniform-indexing")
_LIMIT = "max-binding-array-elements-per-shader-stage"
_BOUNDS_CHECKS = 1

CFFI_TYPES = ('WGPUBindGroupEntryExtras *', 'WGPUBindGroupLayoutEntryExtras *', 'WGPUTextureView[]',
              'WGPUExtent3D *', 'WGPUTexelCopyTextureInfo *', 'WGPUTexelCopyBufferInfo[]',
              'WGPUTexelCopyTextureInfo[]', 'WGPUExtent3D[]', 'WGPUInstanceExtras *')


def _native():
    from wgpu.backends.wgpu_native import _api
    return _api


_SYSTEMS = {"D3D12": "DX12", "Vulkan": "Vulkan", "Metal": "Metal"}
_MOST_ADAPTERS = 256
_instances: dict = {}


def adapters(system: str, compiler: str = "") -> list:
    from wgpu import gpu
    from wgpu.backends.wgpu_native import _helpers, extras
    api = _native()
    _helpers._the_instance = _instances.get((system, compiler))
    if _helpers._the_instance is None:
        chosen = {"dx12_compiler": "Dxc", "dxc_path": compiler} if compiler else {}
        extras.set_instance_extras(backends=[_SYSTEMS[system]], **chosen)
        _instances[system, compiler] = _helpers._the_instance
    found = api.ffi.new("WGPUAdapter[]", _MOST_ADAPTERS)
    count = api.libf.wgpuInstanceEnumerateAdapters(_helpers._the_instance, api.ffi.NULL, found)
    return [gpu._create_adapter(found[i]) for i in range(count)]


def all_systems() -> None:
    from wgpu.backends.wgpu_native import _helpers
    _helpers._the_instance = None


def arrays_supported(adapter, count: int) -> bool:
    try:
        return set(FEATURES) <= set(adapter.features) and int(adapter.limits.get(_LIMIT, 0)) >= count
    except Exception:
        return False


def request_device(adapter, count: int, features: list, limits: dict):
    api = _native()
    ffi, lib, libf = api.ffi, api.lib, api.libf
    request = libf.wgpuAdapterRequestDevice

    def with_limit(adapter_id, descriptor, callback_info):
        chained = descriptor.requiredLimits.nextInChain
        if chained != ffi.NULL and chained.sType == lib.WGPUSType_NativeLimits:
            ffi.cast("WGPUNativeLimits *", chained).maxBindingArrayElementsPerShaderStage = count
        return request(adapter_id, descriptor, callback_info)

    libf.wgpuAdapterRequestDevice = with_limit
    try:
        device = adapter.request_device_sync(required_features=list(features) + list(FEATURES),
                                             required_limits=limits)
    finally:
        libf.wgpuAdapterRequestDevice = request
    if int(device.limits.get(_LIMIT, 0)) < count:
        raise RuntimeError("the device has no texture arrays")
    return device


def array_layout(device, count: int, visibility: int):
    api = _native()
    ffi, lib = api.ffi, api.lib
    extras = ffi.new("WGPUBindGroupLayoutEntryExtras *")
    extras.chain.sType = lib.WGPUSType_BindGroupLayoutEntryExtras
    extras.count = count
    entries = ffi.new("WGPUBindGroupLayoutEntry[]", 1)
    entries[0].nextInChain = ffi.cast("WGPUChainedStruct *", extras)
    entries[0].visibility = int(visibility)
    entries[0].texture.sampleType = lib.WGPUTextureSampleType_Float
    entries[0].texture.viewDimension = lib.WGPUTextureViewDimension_2D
    descriptor = ffi.new("WGPUBindGroupLayoutDescriptor *")
    descriptor.entryCount = 1
    descriptor.entries = entries
    handle = api.libf.wgpuDeviceCreateBindGroupLayout(device._internal, descriptor)
    return api.GPUBindGroupLayout("", handle, device)


def array_group(device, layout, views: list):
    api = _native()
    ffi, lib = api.ffi, api.lib
    handles = ffi.new("WGPUTextureView[]", [view._internal for view in views])
    extras = ffi.new("WGPUBindGroupEntryExtras *")
    extras.chain.sType = lib.WGPUSType_BindGroupEntryExtras
    extras.textureViews = handles
    extras.textureViewCount = len(views)
    entries = ffi.new("WGPUBindGroupEntry[]", 1)
    entries[0].nextInChain = ffi.cast("WGPUChainedStruct *", extras)
    descriptor = ffi.new("WGPUBindGroupDescriptor *")
    descriptor.layout = layout._internal
    descriptor.entryCount = 1
    descriptor.entries = entries
    handle = api.libf.wgpuDeviceCreateBindGroup(device._internal, descriptor)
    return api.GPUBindGroup("", handle, device)


_FORMATS = {"rgba8unorm": ("RGBA8Unorm", True), "bc1-rgba-unorm": ("BC1RGBAUnorm", True),
            "bc2-rgba-unorm": ("BC2RGBAUnorm", True), "bc3-rgba-unorm": ("BC3RGBAUnorm", True),
            "bc4-r-unorm": ("BC4RUnorm", False), "bc5-rg-unorm": ("BC5RGUnorm", False),
            "bc7-rgba-unorm": ("BC7RGBAUnorm", True), "r8unorm": ("R8Unorm", False)}


def texture(device, width: int, height: int, levels: int, usage: int, kind: str = "rgba8unorm"):
    api = _native()
    ffi, lib = api.ffi, api.lib
    name, colours = _FORMATS[kind]
    descriptor = ffi.new("WGPUTextureDescriptor *")
    descriptor.usage = int(usage)
    descriptor.dimension = lib.WGPUTextureDimension_2D
    descriptor.size.width, descriptor.size.height, descriptor.size.depthOrArrayLayers = width, height, 1
    descriptor.format = getattr(lib, "WGPUTextureFormat_" + name)
    descriptor.mipLevelCount, descriptor.sampleCount = levels, 1
    if colours:
        formats = ffi.new("WGPUTextureFormat[]", [getattr(lib, f"WGPUTextureFormat_{name}Srgb")])
        descriptor.viewFormatCount, descriptor.viewFormats = 1, formats
    handle = api.libf.wgpuDeviceCreateTexture(device._internal, descriptor)
    return api.GPUTexture("", handle, device, {
        "size": (width, height, 1), "mip_level_count": levels, "sample_count": 1, "dimension": "2d",
        "format": kind, "usage": int(usage), "texture_binding_view_dimension": None})


def write_levels(device, target, chain: list, block_bytes: int = 0, texel_bytes: int = 4) -> None:
    api = _native()
    ffi, lib, write = api.ffi, api.lib, api.libf.wgpuQueueWriteTexture
    queue = device.queue._internal
    place = ffi.new("WGPUTexelCopyTextureInfo *")
    place.texture, place.aspect = target._internal, lib.WGPUTextureAspect_All
    layout, size = ffi.new("WGPUTexelCopyBufferLayout *"), ffi.new("WGPUExtent3D *")
    size.depthOrArrayLayers = 1
    for level, (width, height, data) in enumerate(chain):
        place.mipLevel = level
        if block_bytes:
            across, down = (width + 3) // 4, (height + 3) // 4
            layout.bytesPerRow, layout.rowsPerImage = across * block_bytes, down
            width, height = across * 4, down * 4
        else:
            layout.bytesPerRow, layout.rowsPerImage = width * texel_bytes, height
        size.width, size.height = width, height
        memory = ffi.from_buffer(data)
        write(queue, place, memory, len(memory), layout, size)


def write_buffer(device, buffer, data, offset: int = 0) -> None:
    api = _native()
    memory = api.ffi.from_buffer(data)
    api.libf.wgpuQueueWriteBuffer(device.queue._internal, buffer._internal, offset, memory, len(memory))


class Plan:

    def __init__(self, buffer, copies: list, group=None, steps: list = (), second=None):
        api = _native()
        ffi, lib = api.ffi, api.lib

        def address(pointer) -> int:
            return int(ffi.cast("uintptr_t", pointer))

        count = len(copies)
        sources = ffi.new("WGPUTexelCopyBufferInfo[]", count)
        self.places = ffi.new("WGPUTexelCopyTextureInfo[]", count)
        extents = ffi.new("WGPUExtent3D[]", count)
        for level, (offset, pitch, rows, width, height) in enumerate(copies):
            sources[level].buffer = buffer._internal
            sources[level].layout.offset = offset
            sources[level].layout.bytesPerRow = pitch
            sources[level].layout.rowsPerImage = rows
            self.places[level].aspect = lib.WGPUTextureAspect_All
            extents[level].width, extents[level].height, extents[level].depthOrArrayLayers = width, height, 1
        offsets = ffi.new("uint32_t []", [step[1] or 0 for step in steps] or [0])
        self.buffer = address(buffer._internal)
        self.group, self.second = (address(g._internal) if g is not None else 0 for g in (group, second))
        self.steps = [(address(pipeline._internal), int(offset is not None), address(offsets + i), across, down)
                      for i, (pipeline, offset, across, down) in enumerate(steps)]
        self.copies = [(address(sources + i), address(self.places + i), address(extents + i))
                       for i in range(count)]
        self._kept = sources, extents, offsets, buffer, group, second, steps


class Calls:

    def __init__(self):
        import ctypes
        api = _native()

        def quick(name: str, result, *arguments):
            address = int(api.ffi.cast("uintptr_t", getattr(api.lib, name)))
            return ctypes.PYFUNCTYPE(result, *arguments)(address)

        pointer, number = ctypes.c_void_p, ctypes.c_uint32
        self._begin = quick("wgpuCommandEncoderBeginComputePass", pointer, pointer, pointer)
        self._pipeline = quick("wgpuComputePassEncoderSetPipeline", None, pointer, pointer)
        self._group = quick("wgpuComputePassEncoderSetBindGroup", None,
                            pointer, number, pointer, ctypes.c_size_t, pointer)
        self._dispatch = quick("wgpuComputePassEncoderDispatchWorkgroups", None,
                               pointer, number, number, number)
        self._end = quick("wgpuComputePassEncoderEnd", None, pointer)
        self._end_of_pass = quick("wgpuComputePassEncoderRelease", None, pointer)
        self._copy = quick("wgpuCommandEncoderCopyBufferToTexture", None, pointer, pointer, pointer, pointer)
        size = ctypes.c_uint64
        self._copy_part = quick("wgpuCommandEncoderCopyBufferToBuffer", None,
                                pointer, pointer, size, pointer, size, size)

    def run(self, device, plan: Plan, target=None, skip: int = 0, part: tuple | None = None,
            down: int = 0) -> None:
        api = _native()
        ffi, lib, libf = api.ffi, api.lib, api.libf
        first = max(0, skip)
        for level in range(first, len(plan.copies)):
            plan.places[level].texture = target._internal
            plan.places[level].mipLevel = level - skip
            plan.places[level].origin.y = down >> level
        encoder = libf.wgpuDeviceCreateCommandEncoder(device._internal, ffi.new("WGPUCommandEncoderDescriptor *"))
        try:
            handle = int(ffi.cast("uintptr_t", encoder))
            if plan.steps:
                compute, pipeline = self._begin(handle, None), None
                if plan.second:
                    self._group(compute, 1, plan.second, 0, None)
                for wanted, offsets, offset, across, down in plan.steps:
                    if wanted != pipeline:
                        self._pipeline(compute, wanted)
                        pipeline = wanted
                    self._group(compute, 0, plan.group, offsets, offset)
                    self._dispatch(compute, across, down, 1)
                self._end(compute)
                self._end_of_pass(compute)
            for source, place, extent in plan.copies[first:]:
                self._copy(handle, source, place, extent)
            if part is not None:
                offset, size, other, there = part
                self._copy_part(handle, plan.buffer, offset, int(ffi.cast("uintptr_t", other._internal)), there, size)
            commands = libf.wgpuCommandEncoderFinish(encoder, ffi.new("WGPUCommandBufferDescriptor *"))
            try:
                libf.wgpuQueueSubmit(device.queue._internal, 1, ffi.new("WGPUCommandBuffer[]", [commands]))
            finally:
                lib.wgpuCommandBufferRelease(commands)
        finally:
            lib.wgpuCommandEncoderRelease(encoder)


def shader_module(device, code: str):
    api = _native()
    ffi, lib = api.ffi, api.lib
    text = ffi.new("char []", code.encode("utf-8"))
    source = ffi.new("WGPUShaderSourceWGSL *")
    source.chain.sType = lib.WGPUSType_ShaderSourceWGSL
    source.code.data = text
    source.code.length = len(text) - 1
    descriptor = ffi.new("WGPUShaderModuleDescriptor *")
    descriptor.nextInChain = ffi.cast("WGPUChainedStruct *", source)
    handle = api.libf.wgpuDeviceCreateShaderModuleTrusted(device._internal, descriptor, _BOUNDS_CHECKS)
    if handle == ffi.NULL:
        raise RuntimeError("shader module creation failed")
    return api.GPUShaderModule("", handle, device)
