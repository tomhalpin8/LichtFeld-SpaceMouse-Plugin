// The installed 3DxWare type library supplies the interfaces. No vendor binaries are bundled.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <wrl/client.h>
#include <new>
#import "libid:7858B9E0-5793-4BE4-9B53-661D922790D2" raw_interfaces_only no_smart_pointers named_guids rename_namespace("tdx")
using Microsoft::WRL::ComPtr;
#define API extern "C" __declspec(dllexport)

struct Session {
    ComPtr<tdx::ISimpleDevice> device;
    ComPtr<tdx::ISensor> sensor;
    bool connected = false;
    ~Session() { if (connected) device->Disconnect(); }
};

API int sm_foreground() {
    DWORD pid = 0;
    GetWindowThreadProcessId(GetForegroundWindow(), &pid);
    return pid == GetCurrentProcessId();
}

// All session calls run on the same dedicated STA, never the renderer thread.
API HRESULT sm_open(Session** out, long* type) {
    *out = nullptr;
    *type = 0;
    HRESULT hr = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
    if (FAILED(hr)) return hr;
    auto* s = new (std::nothrow) Session();
    if (!s) { CoUninitialize(); return E_OUTOFMEMORY; }
    CLSID cls;
    hr = CLSIDFromProgID(L"TDxInput.Device", &cls);
    if (SUCCEEDED(hr)) hr = CoCreateInstance(cls, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&s->device));
    if (SUCCEEDED(hr)) {
        BSTR name = SysAllocString(L"LichtFeld Studio");
        if (name) { s->device->LoadPreferences(name); SysFreeString(name); }
        hr = s->device->Connect();
        s->connected = SUCCEEDED(hr);
    }
    VARIANT_BOOL connected = VARIANT_FALSE;
    if (SUCCEEDED(hr)) hr = s->device->get_IsConnected(&connected);
    if (SUCCEEDED(hr) && !connected) hr = HRESULT_FROM_WIN32(ERROR_DEVICE_NOT_CONNECTED);
    if (SUCCEEDED(hr)) hr = s->device->get_Sensor(&s->sensor);
    if (SUCCEEDED(hr) && !s->sensor) hr = E_NOINTERFACE;
    // Device type is optional metadata. Read motion even on an unidentified model.
    if (SUCCEEDED(hr) && FAILED(s->device->get_Type(type))) *type = 0;
    if (FAILED(hr)) { delete s; CoUninitialize(); return hr; }
    *out = s;
    return S_OK;
}

API HRESULT sm_read(Session* s, double* axes) {
    MSG msg;
    while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
        TranslateMessage(&msg); DispatchMessageW(&msg);
    }
    VARIANT_BOOL connected = VARIANT_FALSE;
    HRESULT hr = s->device->get_IsConnected(&connected);
    if (FAILED(hr)) return hr;
    if (!connected) return HRESULT_FROM_WIN32(ERROR_DEVICE_NOT_CONNECTED);
    ComPtr<tdx::IVector3D> v;
    ComPtr<tdx::IAngleAxis> r;
    if (FAILED(hr = s->sensor->get_Translation(&v)) || !v) return FAILED(hr) ? hr : E_POINTER;
    if (FAILED(hr = s->sensor->get_Rotation(&r)) || !r) return FAILED(hr) ? hr : E_POINTER;
    double angle = 0;
    if (FAILED(hr = v->get_X(axes)) || FAILED(hr = v->get_Y(axes+1)) ||
        FAILED(hr = v->get_Z(axes+2)) || FAILED(hr = r->get_X(axes+3)) ||
        FAILED(hr = r->get_Y(axes+4)) || FAILED(hr = r->get_Z(axes+5)) ||
        FAILED(hr = r->get_Angle(&angle))) return hr;
    for (int i = 3; i < 6; ++i) axes[i] *= angle;
    return S_OK;
}

API void sm_close(Session* s) { delete s; CoUninitialize(); }
