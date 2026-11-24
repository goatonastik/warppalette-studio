#include <d3d11.h>
#include <d3dcompiler.h>
#include <dxgi1_6.h>
#include <wrl/client.h>
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <new>

using Microsoft::WRL::ComPtr;
#define EXPORT extern "C" __declspec(dllexport)

static const char shader_source[] = R"(
Buffer<uint> source : register(t0);
Buffer<uint> palette : register(t1);
Buffer<float> offsets : register(t2);
RWBuffer<uint> indices : register(u0);

cbuffer Parameters : register(b0) {
    uint source_offset, count, color_count, channels;
    uint paired, groups_x, unused_a, unused_b;
};

float3 rgb(uint color) {
    return float3(color & 255, (color >> 8) & 255, (color >> 16) & 255);
}

[numthreads(128, 1, 1)]
void main(uint3 group : SV_GroupID, uint lane : SV_GroupIndex) {
    uint index = (group.x + group.y * groups_x) * 128 + lane;
    if (index >= count) return;
    precise float3 pixel = rgb(source[source_offset + index]);
    if (channels == 1) {
        pixel = clamp(pixel + offsets[index], 0.0, 255.0);
    } else if (channels == 3) {
        uint address = index * 3;
        pixel = clamp(pixel + float3(offsets[address], offsets[address+1], offsets[address+2]), 0.0, 255.0);
    }
    float best = 1e20, next = 1e20;
    uint first = 0, second = 0;
    for (uint p = 0; p < color_count; ++p) {
        precise float3 delta = pixel - rgb(palette[p]);
        precise float squared = (delta.x * delta.x + delta.y * delta.y) + delta.z * delta.z;
        if (squared < best) {
            next = best;
            second = first;
            best = squared;
            first = p;
        } else if (squared < next) {
            second = p;
            next = squared;
        }
    }
    // Floating RGB perturbations can produce near ties; the caller rechecks these on the CPU.
    uint ambiguous = channels != 0 && next - best <= 0.25 ? 65536 : 0;
    indices[index] = first | (paired ? second << 8 : 0) | ambiguous;
}
)";

struct InputBuffer {
    ComPtr<ID3D11Buffer> storage;
    ComPtr<ID3D11ShaderResourceView> view;
};

struct Context {
    ComPtr<ID3D11Device> device;
    ComPtr<ID3D11DeviceContext> commands;
    ComPtr<ID3D11ComputeShader> shader;
    ComPtr<ID3D11Buffer> parameters, output, staging;
    ComPtr<ID3D11UnorderedAccessView> output_view;
    InputBuffer source, palette, offsets;
    uint32_t source_count = 0;
    uint32_t capacity = 0;
    uint32_t palette_copy[256]{};
    uint32_t palette_count = 0;
    wchar_t adapter_name[128]{};
};

static HRESULT create_device(Context &gpu) {
    D3D_FEATURE_LEVEL level = D3D_FEATURE_LEVEL_11_0;
    ComPtr<IDXGIFactory6> factory;
    if (SUCCEEDED(CreateDXGIFactory1(IID_PPV_ARGS(&factory)))) {
        for (UINT index = 0; ; ++index) {
            ComPtr<IDXGIAdapter1> adapter;
            if (FAILED(factory->EnumAdapterByGpuPreference(
                    index, DXGI_GPU_PREFERENCE_HIGH_PERFORMANCE, IID_PPV_ARGS(&adapter)))) break;
            DXGI_ADAPTER_DESC1 desc{};
            if (FAILED(adapter->GetDesc1(&desc)) || (desc.Flags & DXGI_ADAPTER_FLAG_SOFTWARE)) continue;
            HRESULT hr = D3D11CreateDevice(adapter.Get(), D3D_DRIVER_TYPE_UNKNOWN, nullptr, 0, &level, 1,
                                           D3D11_SDK_VERSION, &gpu.device, nullptr, &gpu.commands);
            if (SUCCEEDED(hr)) {
                wcsncpy_s(gpu.adapter_name, desc.Description, _TRUNCATE);
                return hr;
            }
        }
    }
    HRESULT hr = D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, 0, &level, 1,
                                   D3D11_SDK_VERSION, &gpu.device, nullptr, &gpu.commands);
    if (SUCCEEDED(hr)) {
        ComPtr<IDXGIDevice> dxgi;
        ComPtr<IDXGIAdapter> adapter;
        DXGI_ADAPTER_DESC desc{};
        if (SUCCEEDED(gpu.device.As(&dxgi)) && SUCCEEDED(dxgi->GetAdapter(&adapter))
            && SUCCEEDED(adapter->GetDesc(&desc))) {
            wcsncpy_s(gpu.adapter_name, desc.Description, _TRUNCATE);
        }
    }
    return hr;
}

static HRESULT input_buffer(Context &gpu, uint32_t count, DXGI_FORMAT format,
                            const void *data, InputBuffer &result) {
    InputBuffer next;
    D3D11_BUFFER_DESC desc{};
    desc.ByteWidth = count * 4;
    desc.Usage = data ? D3D11_USAGE_IMMUTABLE : D3D11_USAGE_DEFAULT;
    desc.BindFlags = D3D11_BIND_SHADER_RESOURCE;
    D3D11_SUBRESOURCE_DATA initial{data, 0, 0};
    HRESULT hr = gpu.device->CreateBuffer(&desc, data ? &initial : nullptr, &next.storage);
    if (FAILED(hr)) return hr;
    D3D11_SHADER_RESOURCE_VIEW_DESC view{};
    view.Format = format;
    view.ViewDimension = D3D11_SRV_DIMENSION_BUFFER;
    view.Buffer.NumElements = count;
    hr = gpu.device->CreateShaderResourceView(next.storage.Get(), &view, &next.view);
    if (SUCCEEDED(hr)) result = std::move(next);
    return hr;
}

static HRESULT reserve(Context &gpu, uint32_t count) {
    if (count <= gpu.capacity) return S_OK;
    HRESULT hr = input_buffer(gpu, count * 3, DXGI_FORMAT_R32_FLOAT, nullptr, gpu.offsets);
    if (FAILED(hr)) return hr;
    D3D11_BUFFER_DESC desc{};
    desc.ByteWidth = count * 4;
    desc.Usage = D3D11_USAGE_DEFAULT;
    desc.BindFlags = D3D11_BIND_UNORDERED_ACCESS;
    hr = gpu.device->CreateBuffer(&desc, nullptr, gpu.output.ReleaseAndGetAddressOf());
    if (FAILED(hr)) return hr;
    D3D11_UNORDERED_ACCESS_VIEW_DESC view{};
    view.Format = DXGI_FORMAT_R32_UINT;
    view.ViewDimension = D3D11_UAV_DIMENSION_BUFFER;
    view.Buffer.NumElements = count;
    hr = gpu.device->CreateUnorderedAccessView(gpu.output.Get(), &view, gpu.output_view.ReleaseAndGetAddressOf());
    if (FAILED(hr)) return hr;
    desc.Usage = D3D11_USAGE_STAGING;
    desc.BindFlags = 0;
    desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    hr = gpu.device->CreateBuffer(&desc, nullptr, gpu.staging.ReleaseAndGetAddressOf());
    if (SUCCEEDED(hr)) gpu.capacity = count;
    return hr;
}

EXPORT HRESULT cel_gpu_create(Context **result) {
    *result = nullptr;
    Context *gpu = new (std::nothrow) Context;
    if (!gpu) return E_OUTOFMEMORY;
    HRESULT hr = create_device(*gpu);
    ComPtr<ID3DBlob> compiled;
    if (SUCCEEDED(hr)) {
        hr = D3DCompile(shader_source, sizeof(shader_source)-1, "CelPaletteCompute", nullptr, nullptr,
                        "main", "cs_5_0", D3DCOMPILE_OPTIMIZATION_LEVEL3 | D3DCOMPILE_IEEE_STRICTNESS,
                        0, &compiled, nullptr);
    }
    if (SUCCEEDED(hr)) {
        hr = gpu->device->CreateComputeShader(compiled->GetBufferPointer(), compiled->GetBufferSize(),
                                              nullptr, &gpu->shader);
    }
    if (SUCCEEDED(hr)) {
        D3D11_BUFFER_DESC desc{};
        desc.ByteWidth = 32;
        desc.Usage = D3D11_USAGE_DEFAULT;
        desc.BindFlags = D3D11_BIND_CONSTANT_BUFFER;
        hr = gpu->device->CreateBuffer(&desc, nullptr, &gpu->parameters);
    }
    if (FAILED(hr)) {
        delete gpu;
        return hr;
    }
    *result = gpu;
    return S_OK;
}

EXPORT void cel_gpu_destroy(Context *gpu) {
    delete gpu;
}

EXPORT const wchar_t *cel_gpu_name(const Context *gpu) {
    return gpu->adapter_name;
}

EXPORT HRESULT cel_gpu_set_source(Context *gpu, const uint32_t *rgba, uint32_t count) {
    if (!rgba || !count || count > (1u << 24)) return E_INVALIDARG;
    HRESULT hr = input_buffer(*gpu, count, DXGI_FORMAT_R32_UINT, rgba, gpu->source);
    if (SUCCEEDED(hr)) gpu->source_count = count;
    return hr;
}

EXPORT HRESULT cel_gpu_set_palette(Context *gpu, const uint32_t *colors, uint32_t count) {
    if (!colors || count < 2 || count > 256) return E_INVALIDARG;
    if (gpu->palette_count == count && !std::memcmp(colors, gpu->palette_copy, count * 4)) return S_OK;
    HRESULT hr = input_buffer(*gpu, count, DXGI_FORMAT_R32_UINT, colors, gpu->palette);
    if (SUCCEEDED(hr)) {
        std::memcpy(gpu->palette_copy, colors, count * 4);
        gpu->palette_count = count;
    }
    return hr;
}

EXPORT HRESULT cel_gpu_match(Context *gpu, uint32_t start, uint32_t count, uint32_t channels,
                             const float *offsets, uint32_t paired, uint32_t *result) {
    if (!count || count > (1u << 20) || start > gpu->source_count || count > gpu->source_count - start
        || !result || !gpu->palette_count || (channels != 0 && channels != 1 && channels != 3)
        || (channels && !offsets)) return E_INVALIDARG;
    HRESULT hr = reserve(*gpu, count);
    if (FAILED(hr)) return hr;
    if (channels) {
        D3D11_BOX part{0, 0, 0, count * channels * 4, 1, 1};
        gpu->commands->UpdateSubresource(gpu->offsets.storage.Get(), 0, &part, offsets, 0, 0);
    }
    uint32_t groups = (count + 127) / 128;
    uint32_t width = (std::min)(groups, 1024u);
    const uint32_t config[] = {start, count, gpu->palette_count, channels, paired, width, 0, 0};
    gpu->commands->UpdateSubresource(gpu->parameters.Get(), 0, nullptr, config, 0, 0);
    ID3D11ShaderResourceView *resources[] = {gpu->source.view.Get(), gpu->palette.view.Get(),
                                            channels ? gpu->offsets.view.Get() : nullptr};
    gpu->commands->CSSetShaderResources(0, 3, resources);
    gpu->commands->CSSetUnorderedAccessViews(0, 1, gpu->output_view.GetAddressOf(), nullptr);
    gpu->commands->CSSetConstantBuffers(0, 1, gpu->parameters.GetAddressOf());
    gpu->commands->CSSetShader(gpu->shader.Get(), nullptr, 0);
    gpu->commands->Dispatch(width, (groups + width - 1) / width, 1);
    ID3D11UnorderedAccessView *no_output = nullptr;
    gpu->commands->CSSetUnorderedAccessViews(0, 1, &no_output, nullptr);
    ID3D11ShaderResourceView *empty[] = {nullptr, nullptr, nullptr};
    gpu->commands->CSSetShaderResources(0, 3, empty);
    D3D11_BOX part{0, 0, 0, count * 4, 1, 1};
    gpu->commands->CopySubresourceRegion(gpu->staging.Get(), 0, 0, 0, 0, gpu->output.Get(), 0, &part);
    D3D11_MAPPED_SUBRESOURCE mapped{};
    hr = gpu->commands->Map(gpu->staging.Get(), 0, D3D11_MAP_READ, 0, &mapped);
    if (SUCCEEDED(hr)) {
        std::memcpy(result, mapped.pData, count * 4);
        gpu->commands->Unmap(gpu->staging.Get(), 0);
    }
    return hr;
}
