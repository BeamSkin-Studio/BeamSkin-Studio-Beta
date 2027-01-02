// Started by BeamSkin Studio's Live Skin Maker for plugins of other programs, each time in a process of its own: a plugin
// that crashes takes nothing else with it. See effects() and photoshop.cpp.
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <cstdio>
#include <string>
#include <vector>

int photoshop(int count, wchar_t** args);

static std::string utf8(const std::wstring& text) {
    int size = WideCharToMultiByte(CP_UTF8, 0, text.c_str(), (int)text.size(), nullptr, 0, nullptr, nullptr);
    std::string out(size, 0);
    WideCharToMultiByte(CP_UTF8, 0, text.c_str(), (int)text.size(), &out[0], size, nullptr, nullptr);
    return out;
}

// The .NET runtime that comes with the Skin Maker, with PluginHost.dll in it: effects made for Paint.NET run there.
// effects <folder of the runtime> <PluginHost.dll> <folder for what plugins keep> name=value ...
static int effects(int count, wchar_t** args) {
    using Initialize = int(__stdcall*)(const char*, const char*, int, const char**, const char**, void**, unsigned*);
    using Delegate = int(__stdcall*)(void*, unsigned, const char*, const char*, const char*, void**);
    std::wstring folder = args[2], library = args[3], all = library;
    SetDllDirectoryW(folder.c_str());
    HMODULE runtime = LoadLibraryExW((folder + L"\\coreclr.dll").c_str(), nullptr, LOAD_WITH_ALTERED_SEARCH_PATH);
    if (!runtime) { fprintf(stderr, "no coreclr.dll (%lu)\n", GetLastError()); return 3; }
    WIN32_FIND_DATAW found;
    HANDLE search = FindFirstFileW((folder + L"\\*.dll").c_str(), &found);
    if (search != INVALID_HANDLE_VALUE) {
        do all += L";" + folder + L"\\" + found.cFileName; while (FindNextFileW(search, &found));
        FindClose(search);
    }
    std::vector<std::string> names = {"TRUSTED_PLATFORM_ASSEMBLIES", "NATIVE_DLL_SEARCH_DIRECTORIES", "APP_CONTEXT_BASE_DIRECTORY"};
    std::vector<std::string> values = {utf8(all), utf8(folder + L"\\"), utf8(folder + L"\\")};
    for (int i = 5; i < count; i++) {
        std::string one = utf8(args[i]);
        size_t at = one.find('=');
        if (at == std::string::npos) continue;
        names.push_back(one.substr(0, at));
        values.push_back(one.substr(at + 1));
    }
    std::vector<const char*> n, v;
    for (auto& text : names) n.push_back(text.c_str());
    for (auto& text : values) v.push_back(text.c_str());
    void* host = nullptr;
    unsigned domain = 0;
    auto initialize = (Initialize)GetProcAddress(runtime, "coreclr_initialize");
    auto create = (Delegate)GetProcAddress(runtime, "coreclr_create_delegate");
    if (!initialize || !create) return 4;
    wchar_t own[MAX_PATH * 4];
    GetModuleFileNameW(nullptr, own, MAX_PATH * 4);
    int problem = initialize(utf8(own).c_str(), "BeamSkin Studio", (int)n.size(), n.data(), v.data(), &host, &domain);
    if (problem < 0) { fprintf(stderr, "coreclr_initialize %08x\n", problem); return 5; }
    int(__stdcall* run)(const wchar_t*) = nullptr;
    problem = create(host, domain, "PluginHost", "PluginHost", "Run", (void**)&run);
    if (problem < 0) { fprintf(stderr, "coreclr_create_delegate %08x\n", problem); return 6; }
    return run(args[4]);
}

int wmain(int count, wchar_t** args) {
    SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX | SEM_NOOPENFILEERRORBOX);
    if (count >= 5 && !wcscmp(args[1], L"effects")) return effects(count, args);
    if (count >= 2 && !wcscmp(args[1], L"photoshop")) return photoshop(count, args);
    fprintf(stderr, "This program belongs to BeamSkin Studio and does nothing by itself.\n");
    return 2;
}
