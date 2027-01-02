// Runs filter plugins of Photoshop (.8bf) for BeamSkin Studio's Live Skin Maker. Photoshop itself is not needed and nothing
// of it is used. The layouts and call sequences were learnt from PSFilterPdn, see photoshop.h.
//   photoshop list                    names of files come in, one in a line; what is in each goes out, one JSON in a line
//   photoshop run name=value ...      one filter: file entry source result width height first second selection rect ask at process memory
#define UNICODE
#define _UNICODE
#define NOMINMAX
#include "photoshop.h"
#include <objbase.h>
#include <commdlg.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <functional>
#include <iostream>
#include <map>
#include <memory>
#include <set>
#include <string>
#include <vector>

void forget_descriptor(Handle handle);

namespace {

constexpr int16_t OK = 0, CANCELLED = -128, BAD = -50, FULL = -108, UNKNOWN = -30901, TOLD = -30904;
constexpr int32_t SP_BAD = 0x5061726d, SP_FULL = -108, SP_NOT_FOUND = 0x53214664, SP_NOT_MADE = 0x21494d50, SP_MISSING = -1715;
constexpr Code PHOTOSHOP = code("8BIM");

std::map<std::wstring, std::wstring> asked;
std::string plugin_name, problem;                                           // (problem: what the plugin itself says)
HWND around = nullptr;                                                      // the window that owns the plugin's window

std::string utf8(const std::wstring& text) {
    int size = WideCharToMultiByte(CP_UTF8, 0, text.c_str(), (int)text.size(), nullptr, 0, nullptr, nullptr);
    std::string out(size, 0);
    WideCharToMultiByte(CP_UTF8, 0, text.c_str(), (int)text.size(), &out[0], size, nullptr, nullptr);
    return out;
}
std::wstring wide(const std::string& text, UINT page = CP_UTF8) {
    int size = MultiByteToWideChar(page, 0, text.c_str(), (int)text.size(), nullptr, 0);
    std::wstring out(size, 0);
    MultiByteToWideChar(page, 0, text.c_str(), (int)text.size(), &out[0], size);
    return out;
}
std::string json(const std::string& text) {
    std::string out = "\"";
    char hex[8];
    for (unsigned char c : text) {
        if (c == '"' || c == '\\') { out += '\\'; out += (char)c; }
        else if (c < 32) { snprintf(hex, sizeof hex, "\\u%04x", c); out += hex; }
        else out += (char)c;
    }
    return out + "\"";
}
void say(const std::string& line) { fputs((line + "\n").c_str(), stdout); fflush(stdout); }
std::string trimmed(std::string text) {
    while (!text.empty() && (unsigned char)text.back() <= ' ') text.pop_back();
    size_t at = 0;
    while (at < text.size() && (unsigned char)text[at] <= ' ') at++;
    return text.substr(at);
}
std::string from_pascal(const uint8_t* text) { return text ? std::string((const char*)text + 1, text[0]) : ""; }

// ------------------------------------------------------------------------------------------------ what is in a file

struct Case { uint8_t in, out, flags, more; };                              // in, out: 0 = the filter cannot work with it
struct Found { std::string name, category, entry, why; bool cases = false; Case how[7]{}; };

struct Listing { std::vector<Found> all; bool wanted64; std::string why; };

BOOL CALLBACK one_piece(HMODULE file, LPCWSTR type, LPWSTR name, LONG_PTR to) {
    Listing& listing = *(Listing*)to;
    HRSRC place = FindResourceW(file, name, type);
    HGLOBAL loaded = place ? LoadResource(file, place) : nullptr;
    const uint8_t* at = loaded ? (const uint8_t*)LockResource(loaded) : nullptr;
    size_t size = place ? SizeofResource(file, place) : 0;
    if (!at || size < 10 || *(int32_t*)(at + 2) != 0) return TRUE;
    const uint8_t* end = at + size;
    int count = *(int32_t*)(at + 6);
    at += 10;
    Found found;
    bool filter = false, rgb = true;
    while (count-- > 0 && at + 16 <= end) {
        Code vendor = *(Code*)at, key = *(Code*)(at + 4);
        int length = *(int32_t*)(at + 12);
        const uint8_t* data = at + 16;
        if (length < 0 || data + length > end) break;
        if (vendor == PHOTOSHOP) {
            if (key == code("kind")) filter = *(Code*)data == code("8BFM");
            else if (key == (listing.wanted64 ? code("8664") : code("wx86"))) found.entry = std::string((const char*)data, strnlen((const char*)data, length));
            else if (key == code("mode")) rgb = data[0] & 16;
            else if (key == code("catg")) found.category = trimmed(from_pascal(data));
            else if (key == code("name")) found.name = trimmed(from_pascal(data));
            else if (key == code("fici")) {
                // (some were written by a tool that left the numbers as text: "/x01")
                const uint8_t* from = data;
                uint8_t values[28];
                int n = 0;
                for (; n < 28 && from < end; n++) {
                    if (from[0] == '/' && from + 3 < end && from[1] == 'x' && isxdigit(from[2])) {
                        int value = 0;
                        for (from += 2; from < end && isxdigit(*from); from++) value = value * 16 + (*from <= '9' ? *from - '0' : (*from | 32) - 'a' + 10);
                        values[n] = (uint8_t)value;
                    } else values[n] = *from++;
                }
                if (n == 28) { memcpy(found.how, values, 28); found.cases = true; }
                length = std::max(length, (int)(from - data));
            }
        }
        at = data + ((length + 3) & ~3);
    }
    if (!filter) { listing.why = "kind"; return TRUE; }
    if (!rgb) found.why = "mode";
    else if (found.entry.empty()) found.why = "bits";
    if (found.name.empty() || found.category.rfind("**Hidden", 0) == 0) return TRUE;
    listing.all.push_back(found);
    return TRUE;
}

BOOL CALLBACK old_piece(HMODULE file, LPCWSTR type, LPWSTR name, LONG_PTR to) {
    // the kind before PiPL: { version, sub version, priority, size of the parts, modes, host, names }
    Listing& listing = *(Listing*)to;
    HRSRC place = FindResourceW(file, name, type);
    const uint8_t* at = place ? (const uint8_t*)LockResource(LoadResource(file, place)) : nullptr;
    size_t size = place ? SizeofResource(file, place) : 0;
    if (!at || size < 20) return TRUE;
    Found found;
    size_t length = strnlen((const char*)at, size);
    found.category = trimmed(std::string((const char*)at, length));
    found.name = found.category;
    wchar_t text[256] = L"";
    if (IS_INTRESOURCE(name) && LoadStringW(file, (UINT)(UINT_PTR)name, text, 256)) found.name = trimmed(utf8(text));
    HRSRC code_place = FindResourceW(file, name, L"_8BFM");
    if (code_place) {
        const char* entry = (const char*)LockResource(LoadResource(file, code_place));
        found.entry = trimmed(std::string(entry, strnlen(entry, SizeofResource(file, code_place))));
    }
    if (found.entry.empty() || found.name.empty()) return TRUE;
    listing.all.push_back(found);
    return TRUE;
}

int bits_of(const std::wstring& path) {                                     // 64, 32, or 0 for something else
    FILE* file = _wfopen(path.c_str(), L"rb");
    if (!file) return -1;
    uint8_t head[64];
    int bits = 0;
    uint32_t at = 0;
    uint16_t machine = 0;
    if (fread(head, 1, 64, file) == 64 && head[0] == 'M' && head[1] == 'Z') {
        memcpy(&at, head + 60, 4);
        if (!fseek(file, at + 4, SEEK_SET) && fread(&machine, 2, 1, file) == 1) bits = machine == 0x8664 ? 64 : machine == 0x14c ? 32 : 0;
    }
    fclose(file);
    return bits;
}

Listing look(const std::wstring& path, int& bits) {
    Listing listing;
    bits = bits_of(path);
    listing.wanted64 = bits == 64;
    if (bits <= 0) { listing.why = bits < 0 ? "missing" : "kind"; return listing; }
    HMODULE file = LoadLibraryExW(path.c_str(), nullptr, LOAD_LIBRARY_AS_DATAFILE | LOAD_LIBRARY_AS_IMAGE_RESOURCE);
    if (!file) { listing.why = "damaged"; return listing; }
    if (!EnumResourceNamesW(file, L"PiPL", one_piece, (LONG_PTR)&listing) && listing.all.empty())
        EnumResourceNamesW(file, L"_8BFM", old_piece, (LONG_PTR)&listing);
    FreeLibrary(file);
    if (listing.all.empty() && listing.why.empty()) listing.why = "none";
    return listing;
}

int list() {
    std::string line;
    int count = 0;
    while (std::getline(std::cin, line)) {
        line = trimmed(line);
        if (line.empty()) continue;
        int bits = 0;
        Listing listing = look(wide(line), bits);
        std::string out = "{\"file\":" + json(line) + ",\"bits\":" + std::to_string(bits);
        if (listing.all.empty()) out += ",\"error\":" + json(listing.why) + "}";
        else {
            out += ",\"effects\":[";
            for (size_t i = 0; i < listing.all.size(); i++) {
                const Found& one = listing.all[i];
                out += std::string(i ? "," : "") + "{\"type\":" + json(one.entry) + ",\"name\":" + json(utf8(wide(one.name, CP_ACP)))
                    + ",\"menu\":" + json(utf8(wide(one.category, CP_ACP))) + ",\"why\":" + json(one.why) + "}";
            }
            out += "]}";
        }
        say(out);
        count++;
    }
    say("{\"listed\":" + std::to_string(count) + "}");
    return 0;
}

// ------------------------------------------------------------------------------------------------ memory

// Old plugins put code of their own into it.
HANDLE heap() { static HANDLE made = HeapCreate(HEAP_CREATE_ENABLE_EXECUTE, 0, 0); return made; }

struct Block { void* data; int32_t size; };                                 // a Handle points to one
std::set<Handle> handles;

Handle make_handle(int32_t size) {
    if (size < 0) return nullptr;
    Block* block = (Block*)HeapAlloc(heap(), HEAP_ZERO_MEMORY, sizeof(Block));
    if (!block) return nullptr;
    block->data = HeapAlloc(heap(), HEAP_ZERO_MEMORY, std::max(size, 1));
    block->size = size;
    if (!block->data) { HeapFree(heap(), 0, block); return nullptr; }
    handles.insert((Handle)block);
    return (Handle)block;
}
bool ours(Handle handle) { return handle && handles.count(handle); }
void dispose_handle(Handle handle) {
    if (!ours(handle)) return;
    forget_descriptor(handle);
    handles.erase(handle);
    HeapFree(heap(), 0, ((Block*)handle)->data);
    HeapFree(heap(), 0, handle);
}
bool readable(const void* at, size_t size) {
    MEMORY_BASIC_INFORMATION info;
    return at && VirtualQuery(at, &info, sizeof info) && info.State == MEM_COMMIT && !(info.Protect & (PAGE_NOACCESS | PAGE_GUARD))
        && (const char*)at + size <= (const char*)info.BaseAddress + info.RegionSize;
}
int32_t handle_size(Handle handle) {
    if (ours(handle)) return ((Block*)handle)->size;
    // (one that the plugin made with Windows' own functions)
    if (!readable(handle, sizeof(void*))) return 0;
    if (readable(*handle, 1)) { SIZE_T size = GlobalSize((HGLOBAL)*handle); if (size) return (int32_t)size; }
    return (int32_t)GlobalSize((HGLOBAL)handle);
}
int16_t resize_handle(Handle handle, int32_t size) {
    if (!ours(handle) || size < 0) return BAD;
    Block* block = (Block*)handle;
    void* made = HeapReAlloc(heap(), HEAP_ZERO_MEMORY, block->data, std::max(size, 1));
    if (!made) return FULL;
    block->data = made;
    block->size = size;
    return OK;
}
void* lock_handle(Handle handle, Bool8) { return ours(handle) || readable(handle, sizeof(void*)) ? *handle : nullptr; }
void unlock_handle(Handle) {}
void recover_space(int32_t) {}
Handle handle_of(const std::string& bytes) {
    Handle made = make_handle((int32_t)bytes.size());
    if (made) memcpy(*made, bytes.data(), bytes.size());
    return made;
}
std::string bytes_of(Handle handle) {
    int32_t size = handle_size(handle);
    return size > 0 && readable(*handle, size) ? std::string(*handle, size) : "";
}

std::map<void*, uint32_t> buffers;
int16_t allocate_buffer(int32_t size, void** to) {
    if (!to || size < 0) return BAD;
    *to = calloc(std::max(size, 1), 1);
    if (!*to) return FULL;
    buffers[*to] = size;
    return OK;
}
void* lock_buffer(void* buffer, Bool8) { return buffer; }
void unlock_buffer(void*) {}
void free_buffer(void* buffer) { if (buffers.erase(buffer)) free(buffer); }
int32_t buffer_space() {
    MEMORYSTATUSEX now{sizeof now};
    GlobalMemoryStatusEx(&now);
    // (plugins cut the picture into tiles by this number)
    return (int32_t)std::min<ULONGLONG>({now.ullAvailPhys / 2, now.ullAvailVirtual / 2, sizeof(void*) == 8 ? 0x40000000ull : 0x10000000ull});
}
void* suite_buffer(uint32_t* wanted, uint32_t least) {
    uint32_t size = wanted ? std::max(*wanted, least) : least;
    void* made = nullptr;
    while (allocate_buffer((int32_t)size, &made) != OK && size > least) size = std::max(size / 2, least);
    if (wanted) *wanted = made ? size : 0;
    return made;
}
void suite_free(void** buffer) { if (buffer) { free_buffer(*buffer); *buffer = nullptr; } }
uint32_t suite_size(void* buffer) { auto found = buffers.find(buffer); return found == buffers.end() ? 0 : found->second; }
uint32_t suite_space() { return (uint32_t)buffer_space(); }

std::vector<std::pair<Code, std::string>> resources;                        // (only while the filter runs)
int16_t count_resources(Code type) { return (int16_t)std::count_if(resources.begin(), resources.end(), [&](auto& r) { return r.first == type; }); }
std::pair<Code, std::string>* resource(Code type, int16_t index) {
    for (auto& one : resources) if (one.first == type && --index == 0) return &one;
    return nullptr;
}
Handle get_resource(Code type, int16_t index) { auto one = resource(type, index); return one ? handle_of(one->second) : nullptr; }
void delete_resource(Code type, int16_t index) { if (auto one = resource(type, index)) resources.erase(resources.begin() + (one - resources.data())); }
int16_t add_resource(Code type, Handle data) { resources.push_back({type, bytes_of(data)}); return OK; }

// ------------------------------------------------------------------------------------------------ descriptors: settings with names

struct Value;
struct Descriptor { std::vector<std::pair<Code, Value>> all; Value* find(Code key); void put(Code key, const Value& value); void erase(Code key); };
struct Value {
    Code type = 0, unit = 0, number = 0;                                    // unit: also the class of an object and the kind of an enumeration
    double real = 0;
    std::string bytes;
    std::shared_ptr<Descriptor> object;                                     // also what is in a list, with the places as keys
};
Value* Descriptor::find(Code key) { for (auto& one : all) if (one.first == key) return &one.second; return nullptr; }
void Descriptor::put(Code key, const Value& value) { if (Value* there = find(key)) *there = value; else all.push_back({key, value}); }
void Descriptor::erase(Code key) { all.erase(std::remove_if(all.begin(), all.end(), [&](auto& one) { return one.first == key; }), all.end()); }

void write_out(std::string& out, const Descriptor& from) {
    auto raw = [&](const void* data, size_t size) { out.append((const char*)data, size); };
    uint32_t count = (uint32_t)from.all.size();
    raw(&count, 4);
    for (auto& [key, value] : from.all) {
        uint32_t length = (uint32_t)value.bytes.size();
        uint8_t deeper = value.object ? 1 : 0;
        raw(&key, 4); raw(&value.type, 4); raw(&value.unit, 4); raw(&value.number, 4); raw(&value.real, 8); raw(&length, 4);
        raw(value.bytes.data(), length); raw(&deeper, 1);
        if (deeper) write_out(out, *value.object);
    }
}
bool read_in(const std::string& from, size_t& at, Descriptor& to, int depth = 0) {
    auto raw = [&](void* data, size_t size) { if (at + size > from.size()) return false; memcpy(data, from.data() + at, size); at += size; return true; };
    uint32_t count = 0;
    if (depth > 16 || !raw(&count, 4)) return false;
    while (count--) {
        Code key;
        Value value;
        uint32_t length;
        uint8_t deeper;
        if (!raw(&key, 4) || !raw(&value.type, 4) || !raw(&value.unit, 4) || !raw(&value.number, 4) || !raw(&value.real, 8) || !raw(&length, 4)) return false;
        if (at + length > from.size()) return false;
        value.bytes = from.substr(at, length);
        at += length;
        if (!raw(&deeper, 1)) return false;
        if (deeper) { value.object = std::make_shared<Descriptor>(); if (!read_in(from, at, *value.object, depth + 1)) return false; }
        to.all.push_back({key, value});
    }
    return true;
}

std::map<Handle, std::shared_ptr<Descriptor>> described;                    // which handles are descriptors
}
void forget_descriptor(Handle handle) { described.erase(handle); }
namespace {
Handle describe(const std::shared_ptr<Descriptor>& what) {
    Handle made = make_handle(1);
    if (made) described[made] = what;
    return made;
}
std::shared_ptr<Descriptor> description(Handle handle) { auto found = described.find(handle); return found == described.end() ? nullptr : found->second; }

struct Reading { std::shared_ptr<Descriptor> from; Code* expected; size_t next = 0; Value* now = nullptr; int16_t error = OK; };
std::map<Token, Reading> readings;
std::map<Token, std::shared_ptr<Descriptor>> writings;
Token last_token = 0;

Token open_write() { writings[++last_token] = std::make_shared<Descriptor>(); return last_token; }
int16_t close_write(Token token, Handle* to) {
    if (!to || !writings.count(token)) return BAD;
    *to = describe(writings[token]);
    writings.erase(token);
    return *to ? OK : FULL;
}
int16_t put(Token token, Code key, const Value& value) {
    auto found = writings.find(token);
    if (found == writings.end()) return BAD;
    found->second->put(key, value);
    return OK;
}
Value plain(Code type, Code number = 0, Code unit = 0, double real = 0) { Value v; v.type = type; v.number = number; v.unit = unit; v.real = real; return v; }
Value text(Code type, const std::string& bytes) { Value v; v.type = type; v.bytes = bytes; return v; }
Value object(Code type, Code unit, const std::shared_ptr<Descriptor>& what) { Value v; v.type = type; v.unit = unit; v.object = what; return v; }

int16_t w_integer(Token t, Code k, int32_t v) { return put(t, k, plain(code("long"), (Code)v)); }
int16_t w_float(Token t, Code k, const double* v) { return v ? put(t, k, plain(code("doub"), 0, 0, *v)) : BAD; }
int16_t w_unit(Token t, Code k, Code u, const double* v) { return v ? put(t, k, plain(code("UntF"), 0, u, *v)) : BAD; }
int16_t w_bool(Token t, Code k, Bool8 v) { return put(t, k, plain(code("bool"), v)); }
int16_t w_text(Token t, Code k, Handle v) { return put(t, k, text(code("TEXT"), bytes_of(v))); }
int16_t w_alias(Token t, Code k, Handle v) { return put(t, k, text(code("alis"), bytes_of(v))); }
int16_t w_enum(Token t, Code k, Code type, Code v) { return put(t, k, plain(code("enum"), v, type)); }
int16_t w_class(Token t, Code k, Code v) { return put(t, k, plain(code("type"), v)); }
int16_t w_reference(Token t, Code k, const Reference1* v) { return v ? put(t, k, text(code("obj "), std::string((const char*)v, sizeof *v))) : BAD; }
int16_t w_object(Token t, Code k, Code type, Handle v) {
    if (auto what = description(v)) return put(t, k, object(code("Objc"), type, what));
    Value value = text(code("Objc"), bytes_of(v));
    value.unit = type;
    return put(t, k, value);
}
int16_t w_count(Token t, Code k, uint32_t v) { return put(t, k, plain(code("long"), v)); }
int16_t w_string(Token t, Code k, const uint8_t* v) { return put(t, k, text(code("TEXT"), from_pascal(v))); }

Token open_read(Handle handle, Code* expected) {
    auto from = description(handle);
    if (!from) return 0;
    readings[++last_token] = {from, expected};
    return last_token;
}
int16_t close_read(Token token) { auto found = readings.find(token); if (found == readings.end()) return OK; int16_t error = found->second.error; readings.erase(found); return error; }
Bool8 next_key(Token token, Code* key, Code* type, int32_t* flags) {
    auto found = readings.find(token);
    if (found == readings.end() || !key) return 0;
    Reading& now = found->second;
    if (now.next >= now.from->all.size()) return 0;
    auto& one = now.from->all[now.next++];
    now.now = &one.second;
    *key = one.first;
    if (now.expected) for (Code* at = now.expected; *at; at++) if (*at == *key) *at = code("null");
    if (type) *type = one.second.type;
    if (flags) *flags = 0;
    return 1;
}
template <class F> int16_t reading(Token token, const void* to, F use) {
    auto found = readings.find(token);
    if (found == readings.end()) return BAD;
    if (!to || !found->second.now) return found->second.error = BAD;
    return use(*found->second.now, found->second);
}
double real_of(const Value& v) { return v.type == code("long") ? (double)(int32_t)v.number : v.real; }
int32_t whole_of(const Value& v) { return v.type == code("doub") || v.type == code("UntF") ? (int32_t)std::lround(v.real) : (int32_t)v.number; }
int16_t r_integer(Token t, int32_t* to) { return reading(t, to, [&](Value& v, Reading&) { *to = whole_of(v); return OK; }); }
int16_t r_float(Token t, double* to) { return reading(t, to, [&](Value& v, Reading&) { *to = real_of(v); return OK; }); }
int16_t r_unit(Token t, Code* unit, double* to) { return reading(t, to, [&](Value& v, Reading&) { if (unit) *unit = v.unit; *to = real_of(v); return OK; }); }
int16_t r_bool(Token t, Bool8* to) { return reading(t, to, [&](Value& v, Reading&) { *to = (Bool8)v.number; return OK; }); }
int16_t r_bytes(Token t, Handle* to) { return reading(t, to, [&](Value& v, Reading& now) { *to = handle_of(v.bytes); return *to ? OK : now.error = FULL; }); }
int16_t r_code(Token t, Code* to) { return reading(t, to, [&](Value& v, Reading&) { *to = v.number; return OK; }); }
int16_t r_reference(Token t, Reference1* to) { return reading(t, to, [&](Value& v, Reading&) { memset(to, 0, sizeof *to); memcpy(to, v.bytes.data(), std::min(v.bytes.size(), sizeof *to)); return OK; }); }
int16_t r_object(Token t, Code* type, Handle* to) {
    return reading(t, to, [&](Value& v, Reading& now) { if (type) *type = v.unit; *to = v.object ? describe(v.object) : handle_of(v.bytes); return *to ? OK : now.error = FULL; });
}
int16_t r_count(Token t, uint32_t* to) { return reading(t, to, [&](Value& v, Reading& now) { *to = v.type == code("long") ? v.number : (uint32_t)now.from->all.size(); return OK; }); }
int16_t r_string(Token t, uint8_t* to) {
    return reading(t, to, [&](Value& v, Reading&) { size_t n = std::min<size_t>(v.bytes.size(), 255); to[0] = (uint8_t)n; memcpy(to + 1, v.bytes.data(), n); return OK; });
}
constexpr int16_t COERCED = 2;
int16_t r_pinned(Token t, int32_t low, int32_t high, int32_t* to) {
    return reading(t, to, [&](Value& v, Reading& now) { int32_t is = whole_of(v); *to = std::clamp(is, low, std::max(low, high)); return *to == is ? OK : now.error = COERCED; });
}
int16_t r_pinned_float(Token t, const double* low, const double* high, double* to) {
    return reading(t, to, [&](Value& v, Reading& now) { if (!low || !high) return BAD; double is = real_of(v); *to = std::max(*low, std::min(*high, is)); return *to == is ? OK : now.error = COERCED; });
}
int16_t r_pinned_unit(Token t, const double* low, const double* high, Code* unit, double* to) {
    return reading(t, to, [&](Value& v, Reading& now) {
        if (!low || !high) return BAD;
        if (unit && *unit && v.unit != *unit) return BAD;
        double is = real_of(v);
        *to = std::max(*low, std::min(*high, is));
        return *to == is ? OK : now.error = COERCED;
    });
}

// ------------------------------------------------------------------------------------------------ the picture

class Picture {                                                             // a file with raw pixels; in a 32-bit program only a part of it at a time
    HANDLE file_ = INVALID_HANDLE_VALUE, map_ = nullptr;
    uint8_t* view_ = nullptr;
    int first_ = 0, count_ = 0, part_ = 1;
    bool writes_;
public:
    int width, height;
    size_t row_;
    Picture(const std::wstring& path, int w, int h, int bytes, bool writes) : writes_(writes), width(w), height(h), row_((size_t)w * bytes) {
        file_ = CreateFileW(path.c_str(), GENERIC_READ | (writes ? GENERIC_WRITE : 0), FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING, 0, nullptr);
        map_ = file_ == INVALID_HANDLE_VALUE ? nullptr : CreateFileMappingW(file_, nullptr, writes ? PAGE_READWRITE : PAGE_READONLY, 0, 0, nullptr);
        if (!map_) throw std::string("picture");
        part_ = sizeof(void*) == 8 ? h : std::max<int>(1, (int)(((size_t)32 << 20) / row_));
    }
    ~Picture() { if (view_) UnmapViewOfFile(view_); CloseHandle(map_); CloseHandle(file_); }
    uint8_t* row(int y) {
        if (!view_ || y < first_ || y >= first_ + count_) {
            if (view_) UnmapViewOfFile(view_);
            SYSTEM_INFO info;
            GetSystemInfo(&info);
            int start = y / part_ * part_;
            unsigned long long at = (unsigned long long)start * row_, whole = at / info.dwAllocationGranularity * info.dwAllocationGranularity;
            count_ = std::min(part_, height - start);
            first_ = start;
            view_ = (uint8_t*)MapViewOfFile(map_, writes_ ? FILE_MAP_WRITE : FILE_MAP_READ, (DWORD)(whole >> 32), (DWORD)whole, (SIZE_T)(at - whole + row_ * count_));
            if (!view_) throw std::string("memory");
            shift_ = (size_t)(at - whole);
        }
        return view_ + shift_ + (size_t)(y - first_) * row_;
    }
private:
    size_t shift_ = 0;
};

std::unique_ptr<Picture> source, target, mask;
Rect16 selected{};                                                          // what is around the selection
FilterRecord record;
int16_t picture_case = 4;
uint8_t zap[4];                                                             // what the plugin wants to find where nothing is
bool zaps = false;
int first_color[4] = {0, 0, 0, 255}, second_color[4] = {255, 255, 255, 255};

const int PLACE[4] = {2, 1, 0, 3};                                          // red, green, blue, alpha in the file

struct Area { void* data = nullptr; size_t size = 0; Rect16 rect{}; int lo = -1, hi = -1, rate = 0;
    ~Area() { free(data); }
    bool make(size_t wanted) { if (wanted != size || !data) { free(data); data = malloc(std::max<size_t>(wanted, 1)); size = data ? wanted : 0; } return data != nullptr; }
    void drop() { free(data); data = nullptr; size = 0; rect = {}; lo = hi = -1; rate = 0; } };
Area in_area, out_area, mask_area;

bool some(const Rect16& r) { return r.left < r.right && r.top < r.bottom; }
bool same(const Rect16& a, const Rect16& b) { return !memcmp(&a, &b, sizeof a); }

// Copies a part of a picture to the plugin: `bytes` of the picture for each pixel, the planes lo..hi, smaller by a whole number.
// What lies outside is filled as the plugin asked: with a value, with the pixels of the edge, or not at all.
int16_t fetch(Picture& from, int bytes, const Rect16& r, int lo, int hi, int rate, int16_t padding, uint8_t* to, size_t stride, bool zapping) {
    int planes = hi - lo + 1, wide_ = std::max(1, from.width / rate), high = std::max(1, from.height / rate);
    bool outside = r.left < 0 || r.top < 0 || r.right > wide_ || r.bottom > high;
    if (outside && padding != -1 && padding != -2 && (padding < 0 || padding > 255)) return BAD;
    int map[256];
    for (int p = 0; p < planes; p++) { int plane = lo + p; map[p] = plane < 0 || plane >= bytes ? -1 : bytes == 4 ? PLACE[plane] : plane; }
    int left = std::clamp<int>(r.left, 0, wide_), right = std::clamp<int>(r.right, left, wide_), width = r.right - r.left;
    std::vector<uint32_t> sums(rate > 1 ? (size_t)wide_ * bytes : 0);
    std::vector<uint8_t> shrunk(rate > 1 ? (size_t)wide_ * bytes : 0);
    for (int y = r.top; y < r.bottom; y++) {
        uint8_t* out = to + (size_t)(y - r.top) * stride;
        int at = y;
        if (y < 0 || y >= high) {
            if (padding != -1) { if (padding >= 0) memset(out, padding, (size_t)width * planes); continue; }
            at = std::clamp(y, 0, high - 1);
        }
        const uint8_t* row;
        if (rate > 1) {
            std::fill(sums.begin(), sums.end(), 0u);
            for (int k = 0; k < rate; k++) {
                const uint8_t* line = from.row(std::min(at * rate + k, from.height - 1));
                for (int x = left; x < std::max(right, std::min(left + 1, wide_)); x++)
                    for (int s = 0; s < rate; s++) for (int b = 0; b < bytes; b++) sums[(size_t)x * bytes + b] += line[(size_t)std::min(x * rate + s, from.width - 1) * bytes + b];
            }
            for (size_t i = 0; i < sums.size(); i++) shrunk[i] = (uint8_t)(sums[i] / (uint32_t)(rate * rate));
            row = shrunk.data();
        } else row = from.row(at);
        for (int p = 0; p < planes; p++) {
            uint8_t* o = out + p;
            int m = map[p];
            if (m < 0) { for (int x = 0; x < width; x++, o += planes) *o = 0; continue; }
            uint8_t low = padding >= 0 ? (uint8_t)padding : row[m], up = padding >= 0 ? (uint8_t)padding : row[(size_t)(wide_ - 1) * bytes + m];
            int x = r.left;
            bool keep = padding == -2;
            for (; x < std::min<int>(left, r.right); x++, o += planes) if (!keep) *o = low;
            const uint8_t* i = row + (size_t)left * bytes;
            if (zapping && m < 3) for (x = left; x < right; x++, i += bytes, o += planes) *o = i[3] ? i[m] : zap[m];
            else for (x = left; x < right; x++, i += bytes, o += planes) *o = i[m];
            for (x = std::max<int>(right, r.left); x < r.right; x++, o += planes) if (!keep) *o = up;
        }
    }
    return OK;
}

void store() {                                                              // what the plugin made goes into the result
    if (!out_area.data || !some(out_area.rect)) return;
    const Rect16& r = out_area.rect;
    int planes = out_area.hi - out_area.lo + 1;
    int left = std::max<int>(r.left, 0), right = std::min<int>(r.right, target->width);
    for (int y = std::max<int>(r.top, 0); y < std::min<int>(r.bottom, target->height); y++) {
        const uint8_t* row = (uint8_t*)out_area.data + (size_t)(y - r.top) * (size_t)(r.right - r.left) * planes;
        uint8_t* to = target->row(y);
        for (int p = 0; p < planes; p++) {
            int plane = out_area.lo + p;
            if (plane < 0 || plane > 3 || (plane == 3 && picture_case != 4 && picture_case != 5)) continue;
            const uint8_t* i = row + (size_t)(left - r.left) * planes + p;
            uint8_t* o = to + (size_t)left * 4 + PLACE[plane];
            for (int x = left; x < right; x++, i += planes, o += 4) *o = *i;
        }
    }
}

int rate_of(int32_t fixed) { return std::max(1, (int)std::lround(fixed / 65536.0)); }

int16_t advance() {
    try {
        store();
        out_area.rect = {};
        int16_t error;
        if (record.haveMask && some(record.maskRect)) {
            const Rect16& r = record.maskRect;
            size_t width = r.right - r.left;
            if (!mask_area.make(width * (r.bottom - r.top))) return FULL;
            error = fetch(*mask, 1, r, 0, 0, rate_of(record.maskRate), record.maskPadding, (uint8_t*)mask_area.data, width, false);
            if (error) return error;
            record.maskData = mask_area.data;
            record.maskRowBytes = (int32_t)width;
        } else { mask_area.drop(); record.maskData = nullptr; record.maskRowBytes = 0; }
        if (some(record.inRect)) {
            const Rect16& r = record.inRect;
            int planes = record.inHiPlane - record.inLoPlane + 1, rate = rate_of(record.inputRate);
            if (planes < 1 || planes > 255) return BAD;
            // (a plugin that asks for the same part again gets it again: it may have worked in it)
            size_t stride = (size_t)(r.right - r.left) * planes;
            if (!in_area.make(stride * (r.bottom - r.top))) return FULL;
            error = fetch(*source, 4, r, record.inLoPlane, record.inHiPlane, rate, record.inputPadding, (uint8_t*)in_area.data, stride, zaps);
            if (error) return error;
            record.inData = in_area.data;
            record.inRowBytes = (int32_t)stride;
            record.inColumnBytes = planes;
            record.inPlaneBytes = 1;
        } else { in_area.drop(); record.inData = nullptr; record.inRowBytes = 0; }
        if (some(record.outRect)) {
            const Rect16& r = record.outRect;
            int planes = record.outHiPlane - record.outLoPlane + 1;
            if (planes < 1 || planes > 255) return BAD;
            size_t stride = (size_t)(r.right - r.left) * planes;
            if (!out_area.make(stride * (r.bottom - r.top))) return FULL;
            error = fetch(*target, 4, r, record.outLoPlane, record.outHiPlane, 1, record.outputPadding, (uint8_t*)out_area.data, stride, false);
            if (error) return error;
            out_area.rect = r;
            out_area.lo = record.outLoPlane;
            out_area.hi = record.outHiPlane;
            record.outData = out_area.data;
            record.outRowBytes = (int32_t)stride;
            record.outColumnBytes = planes;
            record.outPlaneBytes = 1;
        } else { out_area.drop(); record.outData = nullptr; record.outRowBytes = 0; }
        return OK;
    } catch (const std::string&) { return FULL; } catch (const std::bad_alloc&) { return FULL; }
}

// ------------------------------------------------------------------------------------------------ what the plugin may ask

Bool8 test_abort() { return 0; }                                            // (the Skin Maker ends the whole program)
void progress(int32_t done, int32_t total) {
    static int last = -1;
    static ULONGLONG when = 0;
    int now = total > 0 ? (int)std::clamp<int64_t>((int64_t)done * 100 / total, 0, 100) : 0;
    if (now == last || GetTickCount64() - when < 60) return;
    last = now;
    when = GetTickCount64();
    say("{\"progress\":" + std::to_string(now) + "}");
}
void process_event(void*) {}
void host_proc(int16_t, intptr_t*) {}

int16_t display_pixels(const PixelMap* from, const Rect32* part, int32_t row, int32_t col, void* context) {
    if (!from || !part || !context || !from->base || !from->rowBytes) return -30100;
    int width = part->right - part->left, height = part->bottom - part->top;
    if (width <= 0 || height <= 0) return OK;
    int top = part->top, left = part->left;
    if (!memcmp(&from->bounds, part, sizeof *part)) top = left = 0;
    std::vector<uint32_t> pixels((size_t)width * height);
    const PixelMask* clear = from->version >= 1 ? from->masks : nullptr;
    if (clear && (!clear->data || !clear->rowBytes || !clear->colBytes)) clear = nullptr;
    bool gray = from->mode == 1;                                            // (one plane for all three)
    for (int y = 0; y < height; y++) {
        const uint8_t* in = (const uint8_t*)from->base + (intptr_t)(y + top) * from->rowBytes + (intptr_t)left * from->colBytes;
        const uint8_t* a = clear ? (const uint8_t*)clear->data + (intptr_t)(y + top) * clear->rowBytes + (intptr_t)left * clear->colBytes : nullptr;
        for (int x = 0; x < width; x++, in += from->colBytes) {
            int r = in[0], g = gray ? r : in[from->planeBytes], b = gray ? r : in[2 * from->planeBytes];
            if (a) {
                int alpha = clear->kind == 4 ? 255 - *a : *a, back = ((x + col) / 8 + (y + row) / 8) & 1 ? 191 : 255;
                r = (r * alpha + back * (255 - alpha)) / 255; g = (g * alpha + back * (255 - alpha)) / 255; b = (b * alpha + back * (255 - alpha)) / 255;
                a += clear->colBytes;
            }
            pixels[(size_t)y * width + x] = (uint32_t)(r << 16 | g << 8 | b);
        }
    }
    BITMAPINFO info{};
    info.bmiHeader = {sizeof(BITMAPINFOHEADER), width, -height, 1, 32, BI_RGB};
    SetDIBitsToDevice((HDC)context, col, row, width, height, 0, 0, 0, height, pixels.data(), &info, DIB_RGB_COLORS);
    return OK;
}

// Colours: everything goes through red, green and blue. 0 RGB, 1 HSB, 2 CMYK, 3 Lab, 4 gray, 5 HSL, 6 XYZ, all in 0..255.
void to_rgb(int space, const double in[4], double out[3]) {
    double a = in[0] / 255, b = in[1] / 255, c = in[2] / 255;
    auto hue = [](double p, double q, double t) { t -= std::floor(t); return t < 1 / 6. ? p + (q - p) * 6 * t : t < .5 ? q : t < 2 / 3. ? p + (q - p) * (2 / 3. - t) * 6 : p; };
    auto from_xyz = [&](double X, double Y, double Z) {
        double l[3] = {3.2404542 * X - 1.5371385 * Y - .4985314 * Z, -.969266 * X + 1.8760108 * Y + .041556 * Z, .0556434 * X - .2040259 * Y + 1.0572252 * Z};
        for (int i = 0; i < 3; i++) { double v = std::clamp(l[i], 0., 1.); out[i] = v <= .0031308 ? 12.92 * v : 1.055 * std::pow(v, 1 / 2.4) - .055; }
    };
    if (space == 1) {
        double h = (a - std::floor(a)) * 6, f = h - std::floor(h), p = c * (1 - b), q = c * (1 - b * f), t = c * (1 - b * (1 - f));
        double all[6][3] = {{c, t, p}, {q, c, p}, {p, c, t}, {p, q, c}, {t, p, c}, {c, p, q}};
        for (int i = 0; i < 3; i++) out[i] = all[(int)h % 6][i];
    } else if (space == 5) {
        double q = c < .5 ? c * (1 + b) : c + b - c * b, p = 2 * c - q;
        out[0] = hue(p, q, a + 1 / 3.); out[1] = hue(p, q, a); out[2] = hue(p, q, a - 1 / 3.);
    } else if (space == 2) { double k = in[3] / 255; out[0] = a * k; out[1] = b * k; out[2] = c * k; }
    else if (space == 4) out[0] = out[1] = out[2] = a;
    else if (space == 3) {
        double L = a * 100, y = (L + 16) / 116, x = y + (in[1] - 128) / 500, z = y - (in[2] - 128) / 200;
        auto f = [](double t) { return t > 6 / 29. ? t * t * t : 3 * 36 / 841. * (t - 4 / 29.); };
        from_xyz(.95047 * f(x), f(y), 1.08883 * f(z));
    } else if (space == 6) from_xyz(a, b, c);
    else { out[0] = a; out[1] = b; out[2] = c; }
    for (int i = 0; i < 3; i++) out[i] = std::clamp(out[i], 0., 1.);
}
void from_rgb(int space, const double in[3], double out[4]) {
    double r = in[0], g = in[1], b = in[2], high = std::max({r, g, b}), low = std::min({r, g, b}), d = high - low, h = 0;
    if (d > 0) h = (high == r ? (g - b) / d + (g < b ? 6 : 0) : high == g ? (b - r) / d + 2 : (r - g) / d + 4) / 6;
    double linear[3];
    for (int i = 0; i < 3; i++) linear[i] = in[i] <= .04045 ? in[i] / 12.92 : std::pow((in[i] + .055) / 1.055, 2.4);
    double X = .4124564 * linear[0] + .3575761 * linear[1] + .1804375 * linear[2], Y = .2126729 * linear[0] + .7151522 * linear[1] + .072175 * linear[2], Z = .0193339 * linear[0] + .119192 * linear[1] + .9503041 * linear[2];
    out[3] = 0;
    if (space == 1) { out[0] = h; out[1] = high ? d / high : 0; out[2] = high; }
    else if (space == 5) { double l = (high + low) / 2; out[0] = h; out[1] = d ? d / (1 - std::fabs(2 * l - 1)) : 0; out[2] = l; }
    else if (space == 2) { out[0] = high ? r / high : 1; out[1] = high ? g / high : 1; out[2] = high ? b / high : 1; out[3] = high; }
    else if (space == 4) out[0] = out[1] = out[2] = .299 * r + .587 * g + .114 * b;
    else if (space == 3) {
        auto f = [](double t) { return t > 216 / 24389. ? std::cbrt(t) : t * 841 / 108 + 4 / 29.; };
        double x = f(X / .95047), y = f(Y), z = f(Z / 1.08883);
        out[0] = (116 * y - 16) / 100; out[1] = (500 * (x - y) + 128) / 255; out[2] = (200 * (y - z) + 128) / 255;
    } else if (space == 6) { out[0] = X; out[1] = Y; out[2] = Z; }
    else { out[0] = r; out[1] = g; out[2] = b; }
    for (int i = 0; i < 4; i++) out[i] = std::clamp(out[i], 0., 1.) * 255;
}
bool convert(int from, int to, const double in[4], double out[4]) {
    if (from < 0 || from > 6 || to < 0 || to > 6) return false;
    double rgb[3];
    to_rgb(from, in, rgb);
    from_rgb(to, rgb, out);
    return true;
}
bool pick(double rgb[3]) {
    static COLORREF custom[16];
    CHOOSECOLORW choice{sizeof choice, around};
    choice.rgbResult = RGB((int)std::lround(rgb[0] * 255), (int)std::lround(rgb[1] * 255), (int)std::lround(rgb[2] * 255));
    choice.lpCustColors = custom;
    choice.Flags = CC_RGBINIT | CC_FULLOPEN | CC_ANYCOLOR;
    if (HWND front = GetForegroundWindow()) { DWORD whose; GetWindowThreadProcessId(front, &whose); if (whose == GetCurrentProcessId()) choice.hwndOwner = front; }
    if (!ChooseColorW(&choice)) return false;
    rgb[0] = GetRValue(choice.rgbResult) / 255.; rgb[1] = GetGValue(choice.rgbResult) / 255.; rgb[2] = GetBValue(choice.rgbResult) / 255.;
    return true;
}
int16_t color_services(ColorInfo* info) {
    if (!info) return BAD;
    double in[4], out[4] = {0, 0, 0, 0}, rgb[3];
    for (int i = 0; i < 4; i++) in[i] = info->parts[i];
    int from = info->from, to = info->to;
    if (info->selector == 0) {
        to_rgb(std::max(from, 0), in, rgb);
        if (!pick(rgb)) return CANCELLED;
        if (to < 0) info->to = (int16_t)(to = 0);
        from_rgb(to, rgb, out);
    } else if (info->selector == 1) { if (!convert(from, to, in, out)) return BAD; }
    else if (info->selector == 2) {
        Point16* at = info->with.point;
        if (!at || at->h < 0 || at->v < 0 || at->h >= source->width || at->v >= source->height) return -30903;
        const uint8_t* pixel = source->row(at->v) + 4 * at->h;
        for (int i = 0; i < 3; i++) rgb[i] = pixel[PLACE[i]] / 255.;
        from_rgb(std::max(to, 0), rgb, out);
    } else if (info->selector == 3) {
        const int* color = info->with.special ? second_color : first_color;
        for (int i = 0; i < 3; i++) rgb[i] = color[i] / 255.;
        from_rgb(std::max(to, 0), rgb, out);
    } else return BAD;
    for (int i = 0; i < 4; i++) info->parts[i] = (int16_t)std::lround(out[i]);
    info->gamutValid = 0;
    return OK;
}

int16_t get_property(Code signature, Code key, int32_t index, intptr_t* simple, Handle* complex) {
    if (signature != PHOTOSHOP) return UNKNOWN;
    auto number = [&](intptr_t value) { if (!simple) return BAD; *simple = value; return OK; };
    auto bytes = [&](const std::string& value) { if (!complex) return BAD; *complex = handle_of(value); return *complex ? OK : FULL; };
    static const char* names[] = {"Red", "Green", "Blue", "Transparency"};
    switch (key) {
    case code("bndH"): case code("bndV"): return number(10 << 16);
    case code("capt"): case code("EXIF"): case code("xmpd"): case code("URL "): return bytes("");
    case code("nmch"): return index >= 0 && index < record.planes ? bytes(names[index]) : UNKNOWN;
    case code("cpyr"): case code("cpyR"): case code("wtch"): case code("nupa"): case code("rorH"): case code("rorV"): case code("rulr"): return number(0);
    case code("grmj"): return number(1 << 16);
    case code("grmn"): return number(4);
    case code("mode"): return number(3);
    case code("intp"): return number(2);
    case code("nuch"): return number(record.planes);
    case code("wkpa"): case code("clpa"): case code("tgpa"): return number(-1);
    case code("sstr"): return bytes("0");
    case code("titl"): return bytes("Skin.psd");
    case code("unnm"): { std::wstring title = L"Skin.psd"; return bytes(std::string((const char*)title.c_str(), title.size() * 2)); }
    case code("docW"): return number(source->width);
    case code("docH"): return number(source->height);
    case code("tltp"): case code("HDPI"): return number(1);
    }
    return UNKNOWN;
}
int16_t set_property(Code signature, Code key, int32_t, intptr_t, Handle) {
    static const std::set<Code> known = {code("bndH"), code("bndV"), code("capt"), code("cpyr"), code("EXIF"), code("xmpd"), code("grmj"), code("grmn"), code("rorH"), code("rorV"), code("URL "), code("wtch")};
    return signature == PHOTOSHOP && known.count(key) ? OK : UNKNOWN;
}

double sample(const ImagePlane* from, double x, double y, int method) {
    int width = from->bounds.right - from->bounds.left, height = from->bounds.bottom - from->bounds.top;
    auto at = [&](int px, int py) { return (double)((const uint8_t*)from->data)[(intptr_t)std::clamp(py, 0, height - 1) * from->rowBytes + (intptr_t)std::clamp(px, 0, width - 1) * from->colBytes]; };
    if (method == 0) return at((int)std::lround(x), (int)std::lround(y));
    int ix = (int)std::floor(x), iy = (int)std::floor(y);
    double fx = x - ix, fy = y - iy;
    if (method == 1) return (at(ix, iy) * (1 - fx) + at(ix + 1, iy) * fx) * (1 - fy) + (at(ix, iy + 1) * (1 - fx) + at(ix + 1, iy + 1) * fx) * fy;
    auto weight = [](double t, double w[4]) { w[0] = ((-.5 * t + 1) * t - .5) * t; w[1] = (1.5 * t - 2.5) * t * t + 1; w[2] = ((-1.5 * t + 2) * t + .5) * t; w[3] = (.5 * t - .5) * t * t; };
    double wx[4], wy[4], sum = 0;
    weight(fx, wx);
    weight(fy, wy);
    for (int j = 0; j < 4; j++) for (int i = 0; i < 4; i++) sum += wx[i] * wy[j] * at(ix - 1 + i, iy - 1 + j);
    return sum;
}
int16_t interpolate(ImagePlane* from, ImagePlane* to, Rect16* area, int32_t* places, int16_t method, bool both) {
    if (!from || !to || !area || !places || method < 0 || method > 2) return -30100;
    for (int y = area->top; y < area->bottom; y++)
        for (int x = area->left; x < area->right; x++, places += both ? 2 : 1) {
            double py = both ? places[0] / 65536. : y, px = places[both ? 1 : 0] / 65536.;
            if (px < from->bounds.left || px >= from->bounds.right || py < from->bounds.top || py >= from->bounds.bottom) continue;
            ((uint8_t*)to->data)[(intptr_t)(y - to->bounds.top) * to->rowBytes + (intptr_t)(x - to->bounds.left) * to->colBytes]
                = (uint8_t)std::clamp(sample(from, px - from->bounds.left, py - from->bounds.top, method), 0., 255.);
        }
    return OK;
}
int16_t interpolate1(ImagePlane* a, ImagePlane* b, Rect16* r, int32_t* p, int16_t m) { return interpolate(a, b, r, p, m, false); }
int16_t interpolate2(ImagePlane* a, ImagePlane* b, Rect16* r, int32_t* p, int16_t m) { return interpolate(a, b, r, p, m, true); }

// ------------------------------------------------------------------------------------------------ suites that are asked for by name

typedef intptr_t Name;                                                      // texts, colours, descriptors, lists and references have numbers
template <class T> struct Store {
    std::map<Name, T> all;
    Name last = 0;
    Name add(const T& value) { all[++last] = value; return last; }
    T* find(Name name) { auto found = all.find(name); return found == all.end() ? nullptr : &found->second; }
};

struct Text { std::wstring text; int users = 1; };
Store<Text> texts;
int32_t z_make(const std::wstring& text, Name* to) { if (!to) return SP_BAD; *to = texts.add({text}); return 0; }
std::wstring z_text(Name name) { Text* found = texts.find(name); return found ? found->text : L""; }
std::string local(const std::wstring& text) {
    int size = WideCharToMultiByte(CP_ACP, 0, text.c_str(), (int)text.size(), nullptr, 0, nullptr, nullptr);
    std::string out(size, 0);
    WideCharToMultiByte(CP_ACP, 0, text.c_str(), (int)text.size(), &out[0], size, nullptr, nullptr);
    return out;
}
int32_t z_unicode(const wchar_t* from, size_t bytes, Name* to) { return from ? z_make(std::wstring(from, wcsnlen(from, bytes / 2)), to) : 0x5041524d; }
int32_t z_c(const char* from, size_t bytes, Name* to) { return from ? z_make(wide(std::string(from, strnlen(from, bytes)), CP_ACP), to) : 0x5041524d; }
int32_t z_pascal(const uint8_t* from, size_t, Name* to) { return from ? z_make(wide(from_pascal(from), CP_ACP), to) : 0x5041524d; }
int32_t z_integer(int32_t value, Name* to) { return z_make(std::to_wstring(value), to); }
int32_t z_fixed(int32_t value, int16_t places, int32_t, int32_t, Name* to) { wchar_t text[64]; swprintf(text, 64, L"%.*f", std::clamp<int>(places, 0, 9), value / 65536.); return z_make(text, to); }
int32_t z_double(double value, Name* to) { wchar_t text[64]; swprintf(text, 64, L"%g", value); return z_make(text, to); }
Name z_empty() { return 0; }
int32_t z_copy(Name from, Name* to) { return z_make(z_text(from), to); }
int32_t z_replace(Name name, uint32_t index, Name with) {
    Text* text = texts.find(name);
    size_t at = text ? text->text.find(L"^" + std::to_wstring(index)) : std::wstring::npos;
    if (at != std::wstring::npos) text->text.replace(at, 1 + std::to_wstring(index).size(), z_text(with));
    return 0;
}
int32_t z_ellipsis(Name name) {
    if (Text* text = texts.find(name)) { std::wstring& t = text->text; if (t.size() >= 3 && t.substr(t.size() - 3) == L"...") t.resize(t.size() - 3); else if (!t.empty() && t.back() == 0x2026) t.pop_back(); }
    return 0;
}
int32_t z_spaces(Name name) { if (Text* text = texts.find(name)) { std::wstring& t = text->text; while (!t.empty() && iswspace(t.back())) t.pop_back(); while (!t.empty() && iswspace(t[0])) t.erase(0, 1); } return 0; }
int32_t z_keys(Name name) { if (Text* text = texts.find(name)) { std::wstring& t = text->text; t.erase(std::remove(t.begin(), t.end(), L'&'), t.end()); } return 0; }
int32_t z_more(Name name) { if (Text* text = texts.find(name)) text->users++; return 0; }
int32_t z_less(Name name) { if (Text* text = texts.find(name)) if (--text->users <= 0) texts.all.erase(name); return 0; }
int32_t z_blank(Name name) { for (wchar_t c : z_text(name)) if (!iswspace(c)) return 0; return 1; }
int32_t z_is_empty(Name name) { return z_text(name).empty(); }
int32_t z_replaces(Name name, uint32_t index) { return z_text(name).find(L"^" + std::to_wstring(index)) != std::wstring::npos; }
uint32_t z_unicode_size(Name name) { return (uint32_t)z_text(name).size() + 1; }
int32_t z_as_unicode(Name name, wchar_t* to, uint32_t size, int32_t check) {
    std::wstring text = z_text(name);
    if (!to || !size) return 0x5041524d;
    if (check && text.size() + 1 > size) return 0x42554646;
    size_t n = std::min<size_t>(text.size(), size - 1);
    memcpy(to, text.c_str(), n * 2);
    to[n] = 0;
    return 0;
}
uint32_t z_c_size(Name name) { return (uint32_t)local(z_text(name)).size() + 1; }
int32_t z_as_c(Name name, char* to, uint32_t size, int32_t check) {
    std::string text = local(z_text(name));
    if (!to || !size) return 0x5041524d;
    if (check && text.size() + 1 > size) return 0x42554646;
    size_t n = std::min<size_t>(text.size(), size - 1);
    memcpy(to, text.c_str(), n);
    to[n] = 0;
    return 0;
}
int32_t z_as_pascal(Name name, uint8_t* to, uint32_t size, int32_t check) {
    std::string text = local(z_text(name));
    if (!to || !size) return 0x5041524d;
    if (check && text.size() + 1 > size) return 0x42554646;
    size_t n = std::min<size_t>({text.size(), size - 1, 255});
    to[0] = (uint8_t)n;
    memcpy(to + 1, text.c_str(), n);
    return 0;
}

// Descriptors, lists and references of the newer kind: all three are a Descriptor here (lists have the places as keys).
typedef std::shared_ptr<Descriptor> Shared;
Store<Shared> things;
Shared thing(Name name) { Shared* found = things.find(name); return found ? *found : nullptr; }
Shared copied(const Shared& from) { auto made = std::make_shared<Descriptor>(*from); for (auto& one : made->all) if (one.second.object) one.second.object = copied(one.second.object); return made; }
int32_t d_make(Name* to) { if (!to) return SP_BAD; *to = things.add(std::make_shared<Descriptor>()); return 0; }
int32_t d_free(Name name) { things.all.erase(name); return 0; }
template <class F> int32_t d_with(Name name, const void* to, F use) { Shared from = thing(name); return from && to ? use(*from) : SP_BAD; }
template <class F> int32_t d_value(Name name, Code key, const void* to, F use) {
    return d_with(name, to, [&](Descriptor& from) { Value* value = from.find(key); return value ? use(*value) : SP_MISSING; });
}
int32_t d_put(Name name, Code key, const Value& value) { Shared to = thing(name); if (!to) return SP_BAD; to->put(key, value); return 0; }
int32_t d_type(Name n, Code k, Code* to) { return d_value(n, k, to, [&](Value& v) { *to = v.type; return 0; }); }
int32_t d_key(Name n, uint32_t index, Code* to) { return d_with(n, to, [&](Descriptor& d) { if (index >= d.all.size()) return SP_MISSING; *to = d.all[index].first; return 0; }); }
int32_t d_has(Name n, Code k, Bool8* to) { return d_with(n, to, [&](Descriptor& d) { *to = d.find(k) != nullptr; return 0; }); }
int32_t d_count(Name n, uint32_t* to) { return d_with(n, to, [&](Descriptor& d) { *to = (uint32_t)d.all.size(); return 0; }); }
int32_t d_equal(Name a, Name b, Bool8* to) { Shared one = thing(a), two = thing(b); if (!one || !two || !to) return SP_BAD; std::string x, y; write_out(x, *one); write_out(y, *two); *to = x == y; return 0; }
int32_t d_erase(Name n, Code k) { Shared d = thing(n); if (!d) return SP_BAD; d->erase(k); return 0; }
int32_t d_clear(Name n) { Shared d = thing(n); if (!d) return SP_BAD; d->all.clear(); return 0; }
int32_t dp_integer(Name n, Code k, int32_t v) { return d_put(n, k, plain(code("long"), (Code)v)); }
int32_t dp_float(Name n, Code k, double v) { return d_put(n, k, plain(code("doub"), 0, 0, v)); }
int32_t dp_unit(Name n, Code k, Code u, double v) { return d_put(n, k, plain(code("UntF"), 0, u, v)); }
int32_t dp_string(Name n, Code k, const char* v) { return v ? d_put(n, k, text(code("TEXT"), v)) : SP_BAD; }
int32_t dp_bool(Name n, Code k, Bool8 v) { return d_put(n, k, plain(code("bool"), v)); }
int32_t dp_list(Name n, Code k, Name v) { Shared what = thing(v); return what ? d_put(n, k, object(code("VlLs"), 0, copied(what))) : SP_BAD; }
int32_t dp_object(Name n, Code k, Code type, Name v) { Shared what = thing(v); return what ? d_put(n, k, object(code("Objc"), type, copied(what))) : SP_BAD; }
int32_t dp_enum(Name n, Code k, Code type, Code v) { return d_put(n, k, plain(code("enum"), v, type)); }
int32_t dp_reference(Name n, Code k, Name v) { Shared what = thing(v); return what ? d_put(n, k, object(code("obj "), 0, copied(what))) : SP_BAD; }
int32_t dp_class(Name n, Code k, Code v) { return d_put(n, k, plain(code("type"), v)); }
int32_t dp_alias(Name n, Code k, Handle v) { return d_put(n, k, text(code("alis"), bytes_of(v))); }
int32_t dg_integer(Name n, Code k, int32_t* to) { return d_value(n, k, to, [&](Value& v) { *to = whole_of(v); return 0; }); }
int32_t dg_float(Name n, Code k, double* to) { return d_value(n, k, to, [&](Value& v) { *to = real_of(v); return 0; }); }
int32_t dg_unit(Name n, Code k, Code* unit, double* to) { return d_value(n, k, to, [&](Value& v) { if (unit) *unit = v.unit; *to = real_of(v); return 0; }); }
int32_t dg_length(Name n, Code k, uint32_t* to) { return d_value(n, k, to, [&](Value& v) { *to = (uint32_t)v.bytes.size(); return 0; }); }
int32_t dg_string(Name n, Code k, char* to, uint32_t size) {
    return d_value(n, k, to, [&](Value& v) { if (size) { size_t c = std::min<size_t>(v.bytes.size(), size - 1); memcpy(to, v.bytes.data(), c); to[c] = 0; } return 0; });
}
int32_t dg_bool(Name n, Code k, Bool8* to) { return d_value(n, k, to, [&](Value& v) { *to = (Bool8)v.number; return 0; }); }
int32_t dg_thing(Name n, Code k, Name* to) { return d_value(n, k, to, [&](Value& v) { if (!v.object) return SP_BAD; *to = things.add(copied(v.object)); return 0; }); }
int32_t dg_object(Name n, Code k, Code* type, Name* to) { return d_value(n, k, to, [&](Value& v) { if (!v.object) return SP_BAD; if (type) *type = v.unit; *to = things.add(copied(v.object)); return 0; }); }
int32_t dg_enum(Name n, Code k, Code* type, Code* to) { return d_value(n, k, to, [&](Value& v) { if (type) *type = v.unit; *to = v.number; return 0; }); }
int32_t dg_class(Name n, Code k, Code* to) { return d_value(n, k, to, [&](Value& v) { *to = v.number; return 0; }); }
int32_t dg_alias(Name n, Code k, Handle* to) { return d_value(n, k, to, [&](Value& v) { *to = handle_of(v.bytes); return *to ? 0 : SP_FULL; }); }
int32_t d_has_all(Name n, const Code* keys, Bool8* to) { return d_with(n, to, [&](Descriptor& d) { if (!keys) return SP_BAD; *to = 1; for (; *keys; keys++) if (!d.find(*keys)) *to = 0; return 0; }); }
int32_t dp_integers(Name n, Code k, uint32_t count, const int32_t* from) {
    if (!from) return SP_BAD;
    auto made = std::make_shared<Descriptor>();
    for (uint32_t i = 0; i < count; i++) made->put(i, plain(code("long"), (Code)from[i]));
    return d_put(n, k, object(code("VlLs"), 0, made));
}
int32_t dg_integers(Name n, Code k, uint32_t count, int32_t* to) {
    return d_value(n, k, to, [&](Value& v) { if (!v.object || v.object->all.size() < count) return SP_BAD; for (uint32_t i = 0; i < count; i++) to[i] = whole_of(v.object->all[i].second); return 0; });
}
int32_t d_as_handle(Name n, Handle* to) { return d_with(n, to, [&](Descriptor&) { *to = describe(copied(thing(n))); return *to ? 0 : SP_FULL; }); }
int32_t d_from_handle(Handle from, Name* to) { Shared what = description(from); if (!what || !to) return SP_BAD; *to = things.add(copied(what)); return 0; }
int32_t dp_z(Name n, Code k, Name v) { return d_put(n, k, text(code("TEXT"), utf8(z_text(v)))); }
int32_t dg_z(Name n, Code k, Name* to) { return d_value(n, k, to, [&](Value& v) { return z_make(wide(v.bytes), to); }); }
int32_t dp_data(Name n, Code k, int32_t size, const void* from) { return from && size >= 0 ? d_put(n, k, text(code("tdta"), std::string((const char*)from, size))) : SP_BAD; }
int32_t dg_data(Name n, Code k, void* to) { return d_value(n, k, to, [&](Value& v) { memcpy(to, v.bytes.data(), v.bytes.size()); return 0; }); }

// lists: the same with the next free place
Code next_place(Name n) { Shared d = thing(n); return d ? (Code)d->all.size() : 0; }
int32_t lp_integer(Name n, int32_t v) { return dp_integer(n, next_place(n), v); }
int32_t lp_float(Name n, double v) { return dp_float(n, next_place(n), v); }
int32_t lp_unit(Name n, Code u, double v) { return dp_unit(n, next_place(n), u, v); }
int32_t lp_string(Name n, const char* v) { return dp_string(n, next_place(n), v); }
int32_t lp_bool(Name n, Bool8 v) { return dp_bool(n, next_place(n), v); }
int32_t lp_list(Name n, Name v) { return dp_list(n, next_place(n), v); }
int32_t lp_object(Name n, Code t, Name v) { return dp_object(n, next_place(n), t, v); }
int32_t lp_enum(Name n, Code t, Code v) { return dp_enum(n, next_place(n), t, v); }
int32_t lp_reference(Name n, Name v) { return dp_reference(n, next_place(n), v); }
int32_t lp_class(Name n, Code v) { return dp_class(n, next_place(n), v); }
int32_t lp_alias(Name n, Handle v) { return dp_alias(n, next_place(n), v); }
int32_t lp_integers(Name n, uint32_t count, const int32_t* from) { if (!from) return SP_BAD; for (uint32_t i = 0; i < count; i++) lp_integer(n, from[i]); return 0; }
int32_t lg_integers(Name n, uint32_t count, int32_t* to) { return d_with(n, to, [&](Descriptor& d) { if (d.all.size() < count) return SP_BAD; for (uint32_t i = 0; i < count; i++) to[i] = whole_of(d.all[i].second); return 0; }); }
int32_t lp_data(Name n, int32_t size, const void* from) { return dp_data(n, next_place(n), size, from); }
int32_t lp_z(Name n, Name v) { return dp_z(n, next_place(n), v); }

// references: one step per entry (key: its place, type: the form, unit: the class); steps are read from the last one on
int32_t rp(Name n, Code cls, Code form, Code number, Code more = 0, const std::string& bytes = "") {
    Value v = plain(form, number, cls);
    v.real = more;
    v.bytes = bytes;
    return d_put(n, next_place(n), v);
}
template <class F> int32_t r_last(Name n, const void* to, F use) { return d_with(n, to, [&](Descriptor& d) { return d.all.empty() ? SP_MISSING : use(d.all.back().second); }); }
int32_t r_form(Name n, Code* to) { return d_with(n, to, [&](Descriptor& d) { *to = d.all.empty() ? 0 : d.all.back().second.type; return 0; }); }
int32_t r_class(Name n, Code* to) { return r_last(n, to, [&](Value& v) { *to = v.unit; return 0; }); }
int32_t rp_name(Name n, Code c, const char* v) { return v ? rp(n, c, code("name"), 0, 0, v) : SP_BAD; }
int32_t rp_index(Name n, Code c, Code v) { return rp(n, c, code("indx"), v); }
int32_t rp_identifier(Name n, Code c, Code v) { return rp(n, c, code("Idnt"), v); }
int32_t rp_offset(Name n, Code c, int32_t v) { return rp(n, c, code("rele"), (Code)v); }
int32_t rp_enum(Name n, Code c, Code t, Code v) { return rp(n, c, code("Enmr"), v, t); }
int32_t rp_property(Name n, Code c, Code v) { return rp(n, c, code("prop"), v); }
int32_t rp_class(Name n, Code c) { return rp(n, c, code("Clss"), 0); }
int32_t rg_length(Name n, uint32_t* to) { return r_last(n, to, [&](Value& v) { *to = (uint32_t)v.bytes.size(); return 0; }); }
int32_t rg_name(Name n, char* to, uint32_t size) { return r_last(n, to, [&](Value& v) { if (size) { size_t c = std::min<size_t>(v.bytes.size(), size - 1); memcpy(to, v.bytes.data(), c); to[c] = 0; } return 0; }); }
int32_t rg_number(Name n, Code* to) { return r_last(n, to, [&](Value& v) { *to = v.number; return 0; }); }
int32_t rg_enum(Name n, Code* type, Code* to) { return r_last(n, to, [&](Value& v) { if (type) *type = (Code)v.real; *to = v.number; return 0; }); }
int32_t rg_container(Name n, Name* to) { return d_with(n, to, [&](Descriptor& d) { if (d.all.size() < 2) { *to = 0; return 0; } auto made = std::make_shared<Descriptor>(d); made->all.pop_back(); *to = things.add(made); return 0; }); }

// settings that a plugin keeps from one time to the next
std::map<std::string, Shared> registry;
int32_t g_register(const char* key, Name what, Bool8) { Shared from = thing(what); if (!key || !from) return SP_BAD; registry[key] = copied(from); return 0; }
int32_t g_erase(const char* key) { if (!key) return SP_BAD; registry.erase(key); return 0; }
int32_t g_get(const char* key, Name* to) { if (!key || !to) return SP_BAD; auto found = registry.find(key); *to = found == registry.end() ? 0 : things.add(copied(found->second)); return 0; }

int32_t e_pascal(const uint8_t* from) { problem = utf8(wide(from_pascal(from), CP_ACP)); return 0; }
int32_t e_c(const char* from) { if (from) problem = utf8(wide(from, CP_ACP)); return 0; }
int32_t e_z(Name from) { problem = utf8(z_text(from)); return 0; }

struct Color { int16_t space; double parts[4]; };
Store<Color> colors;
int32_t c_make(Name* to) { if (!to) return SP_BAD; *to = colors.add({0, {0, 0, 0, 0}}); return 0; }
int32_t c_delete(Name* which) { if (!which) return SP_BAD; colors.all.erase(*which); *which = 0; return 0; }
int32_t c_stuff(Name name, int16_t space, uint8_t a, uint8_t b, uint8_t c, uint8_t d) { Color* to = colors.find(name); if (!to) return SP_BAD; *to = {space, {(double)a, (double)b, (double)c, (double)d}}; return 0; }
int32_t c_extract(Name name, int16_t space, uint8_t* a, uint8_t* b, uint8_t* c, uint8_t* d, Bool8* gamut) {
    Color* from = colors.find(name);
    double out[4];
    if (!from || !a || !b || !c || !d || !convert(from->space, space, from->parts, out)) return SP_BAD;
    uint8_t* to[4] = {a, b, c, d};
    for (int i = 0; i < 4; i++) *to[i] = (uint8_t)std::lround(out[i]);
    if (gamut) *gamut = 0;
    return 0;
}
struct Xyz { uint16_t x, y, z; };
int32_t c_stuff_xyz(Name name, Xyz from) { Color* to = colors.find(name); if (!to) return SP_BAD; *to = {6, {from.x / 257., from.y / 257., from.z / 257., 0}}; return 0; }
int32_t c_extract_xyz(Name name, Xyz* to) { Color* from = colors.find(name); double out[4]; if (!from || !to || !convert(from->space, 6, from->parts, out)) return SP_BAD; *to = {(uint16_t)(out[0] * 257), (uint16_t)(out[1] * 257), (uint16_t)(out[2] * 257)}; return 0; }
template <class T> int32_t c_convert(int16_t from, int16_t to, T* all, int16_t count, double scale) {
    double in[4], out[4];
    for (int n = 0; all && n < count; n++, all += 4) {
        for (int i = 0; i < 4; i++) in[i] = all[i] / scale;
        if (!convert(from, to, in, out)) return SP_BAD;
        for (int i = 0; i < 4; i++) all[i] = (T)std::lround(out[i] * scale);
    }
    return all ? 0 : SP_BAD;
}
int32_t c_convert8(int16_t from, int16_t to, uint8_t* all, int16_t count) { return c_convert(from, to, all, count, 1); }
int32_t c_convert16(int16_t from, int16_t to, uint16_t* all, int16_t count) { return c_convert(from, to, all, count, 32768 / 255.); }
int32_t c_native(Name name, int16_t* to) { Color* from = colors.find(name); if (!from || !to) return SP_BAD; *to = from->space; return 0; }
int32_t c_book(Name, Bool8* to) { if (!to) return SP_BAD; *to = 0; return 0; }
int32_t c_name(Name, Name* to) { return z_make(L"", to); }
int32_t c_pick(Name* name, Name) {
    Color* color = name ? colors.find(*name) : nullptr;
    if (!color) return SP_BAD;
    double rgb[3];
    to_rgb(color->space, color->parts, rgb);
    if (!pick(rgb)) return 0x73746f70;
    *color = {0, {rgb[0] * 255, rgb[1] * 255, rgb[2] * 255, 0}};
    return 0;
}
int32_t c_8to16(const uint8_t* from, uint16_t* to, int16_t count) { if (!from || !to) return SP_BAD; for (int i = 0; i < count; i++) to[i] = (uint16_t)(from[i] * 32768 / 255); return 0; }
int32_t c_16to8(const uint16_t* from, uint8_t* to, int16_t count) { if (!from || !to) return SP_BAD; for (int i = 0; i < count; i++) to[i] = (uint8_t)std::min(from[i] * 255 / 32768, 255); return 0; }
int32_t c_monitor(int16_t from, uint8_t* in, uint8_t* out, int16_t count) {
    if (!in || !out) return SP_BAD;
    memmove(out, in, 4 * (size_t)count);
    return c_convert8(from, 0, out, count);
}

void set_lock(Handle handle, Bool8 lock, void** at, Bool8* before) { if (before) *before = !lock; if (at) *at = lock ? lock_handle(handle, 0) : nullptr; }
HWND main_window() { return around; }
int32_t set_cursor(void*) { return SP_NOT_MADE; }
uint32_t ticks() { return GetTickCount() * 60 / 1000; }
int32_t own_name(void*, Name* to) { return z_make(wide(plugin_name), to); }

BufferProcs buffer_procs = {2, 5, allocate_buffer, lock_buffer, unlock_buffer, free_buffer, buffer_space};
HandleProcs handle_procs = {1, 8, make_handle, dispose_handle, handle_size, resize_handle, lock_handle, unlock_handle, recover_space, dispose_handle};
ResourceProcs resource_procs = {3, 4, count_resources, get_resource, delete_resource, add_resource};
PropertyProcs property_procs = {1, 2, get_property, set_property};
ImageProcs image_procs = {1, 2, interpolate1, interpolate2};
WriteProcs write_procs = {0, 16, open_write, close_write, w_integer, w_float, w_unit, w_bool, w_text, w_alias, w_enum, w_class, w_reference, w_object, w_count, w_string, w_class, w_object};
ReadProcs read_procs = {0, 18, open_read, close_read, next_key, r_integer, r_float, r_unit, r_bool, r_bytes, r_bytes, r_code, r_code, r_reference, r_object, r_count, r_string, r_pinned, r_pinned_float, r_pinned_unit};

#define F(name) (void*)(name)
void* buffer_suite[] = {F(suite_buffer), F(suite_free), F(suite_size), F(suite_space)};
void* handle_suite1[] = {F(make_handle), F(dispose_handle), F(set_lock), F(handle_size), F(resize_handle), F(recover_space)};
void* handle_suite2[] = {F(make_handle), F(dispose_handle), F(dispose_handle), F(set_lock), F(handle_size), F(resize_handle), F(recover_space)};
void* ui_suite[] = {F(process_event), F(display_pixels), F(progress), F(test_abort), F(main_window), F(set_cursor), F(ticks), F(own_name)};
void* text_suite[] = {F(z_unicode), F(z_c), F(z_pascal), F(z_integer), F(z_fixed), F(z_double), F(z_empty), F(z_copy), F(z_replace), F(z_ellipsis), F(z_spaces), F(z_keys),
    F(z_more), F(z_less), F(z_blank), F(z_is_empty), F(z_replaces), F(z_unicode_size), F(z_as_unicode), F(z_c_size), F(z_as_c), F(z_c_size), F(z_as_pascal)};
void* color_suite[] = {F(c_make), F(c_delete), F(c_stuff), F(c_extract), F(c_stuff_xyz), F(c_extract_xyz), F(c_convert8), F(c_convert16), F(c_native), F(c_book), F(c_name),
    F(c_pick), F(c_8to16), F(c_16to8), F(c_monitor)};
void* error_suite[] = {F(e_pascal), F(e_c), F(e_z)};
void* registry_suite[] = {F(g_register), F(g_erase), F(g_get)};
void* descriptor_suite[] = {F(d_make), F(d_free), F(d_type), F(d_key), F(d_has), F(d_count), F(d_equal), F(d_erase), F(d_clear), F(dp_integer), F(dp_float), F(dp_unit), F(dp_string),
    F(dp_bool), F(dp_list), F(dp_object), F(dp_object), F(dp_enum), F(dp_reference), F(dp_class), F(dp_class), F(dp_alias), F(dg_integer), F(dg_float), F(dg_unit), F(dg_length),
    F(dg_string), F(dg_bool), F(dg_thing), F(dg_object), F(dg_object), F(dg_enum), F(dg_thing), F(dg_class), F(dg_class), F(dg_alias), F(d_has_all), F(dp_integers), F(dg_integers),
    F(d_as_handle), F(d_from_handle), F(dp_z), F(dg_z), F(dp_data), F(dg_length), F(dg_data)};
void* list_suite[] = {F(d_make), F(d_free), F(d_type), F(d_count), F(lp_integer), F(lp_float), F(lp_unit), F(lp_string), F(lp_bool), F(lp_list), F(lp_object), F(lp_object), F(lp_enum),
    F(lp_reference), F(lp_class), F(lp_class), F(lp_alias), F(dg_integer), F(dg_float), F(dg_unit), F(dg_length), F(dg_string), F(dg_bool), F(dg_thing), F(dg_object), F(dg_object),
    F(dg_enum), F(dg_thing), F(dg_class), F(dg_class), F(dg_alias), F(lp_integers), F(lg_integers), F(lp_data), F(dg_length), F(dg_data), F(lp_z), F(dg_z)};
void* reference_suite[] = {F(d_make), F(d_free), F(r_form), F(r_class), F(rp_name), F(rp_index), F(rp_identifier), F(rp_offset), F(rp_enum), F(rp_property), F(rp_class), F(rg_length),
    F(rg_name), F(rg_number), F(rg_number), F(rg_number), F(rg_enum), F(rg_number), F(rg_container)};

struct Suite { const char* name; int first, last; const void* procs; };
const Suite SUITES[] = {
    {"Photoshop Buffer Suite for Plug-ins", 1, 1, buffer_suite}, {"Photoshop Handle Suite for Plug-ins", 1, 1, handle_suite1}, {"Photoshop Handle Suite for Plug-ins", 2, 2, handle_suite2},
    {"Photoshop Property Suite for Plug-ins", 1, 1, &property_procs}, {"Photoshop Resource Suite for Plug-ins", 3, 3, &resource_procs}, {"Photoshop UIHooks Suite for Plug-ins", 1, 1, ui_suite},
    {"AS ZString Suite", 1, 1, text_suite}, {"Photoshop ColorSpace Suite for Plug-ins", 1, 1, color_suite}, {"Photoshop Error Suite for Plug-ins", 1, 1, error_suite},
    {"61e608b0-40fd-11d1-8da3-00c04fd5f7ee", 1, 1, registry_suite}, {"df135115-c769-11d0-8079-00c04fd7ec47", 2, 2, descriptor_suite},
    {"df135116-c769-11d0-8079-00c04fd7ec47", 1, 1, list_suite}, {"df135117-c769-11d0-8079-00c04fd7ec47", 2, 2, reference_suite},
};
int32_t acquire(const char* name, int32_t version, const void** to) {
    if (!name || !to) return SP_BAD;
    for (auto& one : SUITES) if (!strcmp(one.name, name) && version >= one.first && version <= one.last) { *to = one.procs; return 0; }
    fprintf(stderr, "suite: %s %d\n", name, version);
    *to = nullptr;
    return SP_NOT_FOUND;
}
int32_t release(const char*, int32_t) { return 0; }
int32_t equal(const char* a, const char* b) { return a == b || (a && b && !strcmp(a, b)); }
int32_t block_make(size_t size, void** to) { if (!to) return SP_BAD; *to = calloc(std::max<size_t>(size, 1), 1); return *to ? 0 : SP_FULL; }
int32_t block_free(void* block) { free(block); return 0; }
int32_t block_resize(void* block, size_t size, void** to) { if (!to) return SP_BAD; void* made = realloc(block, std::max<size_t>(size, 1)); if (!made) return SP_FULL; *to = made; return 0; }
int32_t undefined() { return 0; }
Basic basic = {acquire, release, equal, block_make, block_free, block_resize, undefined};

// ------------------------------------------------------------------------------------------------ what a filter remembers

// 1: a handle of ours, 2: memory of Windows that points to more memory of Windows ("OTOF" behind it), 3: plain memory of Windows
struct Kept { uint8_t how = 0; bool code = false; std::string bytes; };
constexpr int32_t OTOF = 0x464f544f;

Kept keep(void* from) {
    Kept kept;
    if (!from) return kept;
    if (ours((Handle)from)) { kept.how = 1; kept.bytes = bytes_of((Handle)from); return kept; }
    if (buffers.count(from)) { kept.how = 3; kept.bytes.assign((const char*)from, buffers[from]); return kept; }
    if (!readable(from, sizeof(void*) + 4)) return kept;
    SIZE_T size = GlobalSize((HGLOBAL)from);
    if (!size) return kept;
    char* data = (char*)GlobalLock((HGLOBAL)from);
    void* inside = size >= sizeof(void*) ? *(void**)data : nullptr;
    if (size == sizeof(void*) + 4 && *(int32_t*)(data + sizeof(void*)) == OTOF && GlobalSize((HGLOBAL)inside)) {
        MEMORY_BASIC_INFORMATION info{};
        VirtualQuery(inside, &info, sizeof info);
        kept.how = 2;
        kept.code = (info.Protect & (PAGE_EXECUTE | PAGE_EXECUTE_READ | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY)) != 0;
        kept.bytes.assign((const char*)inside, GlobalSize((HGLOBAL)inside));
    } else if (readable(inside, 1) && GlobalSize((HGLOBAL)inside)) { kept.how = 1; kept.bytes.assign((const char*)inside, GlobalSize((HGLOBAL)inside)); }
    else { kept.how = 3; kept.bytes.assign(data, size); }
    GlobalUnlock((HGLOBAL)from);
    return kept;
}
void* bring_back(const Kept& kept) {
    if (kept.how == 1) return handle_of(kept.bytes);
    if (kept.how == 2) {
        char* outer = (char*)GlobalAlloc(GPTR, sizeof(void*) + 4);
        void* inner = kept.code ? HeapAlloc(heap(), 0, kept.bytes.size()) : GlobalAlloc(GPTR, kept.bytes.size());
        memcpy(inner, kept.bytes.data(), kept.bytes.size());
        *(void**)outer = inner;
        *(int32_t*)(outer + sizeof(void*)) = OTOF;
        return outer;
    }
    if (kept.how == 3) { void* made = GlobalAlloc(GPTR, kept.bytes.size()); memcpy(made, kept.bytes.data(), kept.bytes.size()); return made; }
    return nullptr;
}

struct Memory {
    Kept parameters, data;
    Shared script;
    bool known = false;
    void read(const std::wstring& path) {
        FILE* file = path.empty() ? nullptr : _wfopen(path.c_str(), L"rb");
        if (!file) return;
        std::string all;
        char part[4096];
        while (size_t n = fread(part, 1, sizeof part, file)) all.append(part, n);
        fclose(file);
        size_t at = 5;
        auto one = [&](Kept& to) {
            uint32_t size;
            if (at + 6 > all.size()) return false;
            to.how = all[at]; to.code = all[at + 1]; memcpy(&size, &all[at + 2], 4); at += 6;
            if (at + size > all.size()) return false;
            to.bytes = all.substr(at, size); at += size;
            return true;
        };
        if (all.size() < 5 || all.compare(0, 4, "BSP1") || all[4] != (char)sizeof(void*) || !one(parameters) || !one(data)) { parameters = data = {}; return; }
        auto made = std::make_shared<Descriptor>();
        if (at < all.size() && all[at++] && read_in(all, at, *made)) script = made;
        uint32_t count = 0;
        if (at + 4 <= all.size()) { memcpy(&count, &all[at], 4); at += 4; }
        while (count--) {
            uint32_t size;
            if (at + 4 > all.size()) break;
            memcpy(&size, &all[at], 4); at += 4;
            if (at + size > all.size()) break;
            std::string key = all.substr(at, size); at += size;
            auto what = std::make_shared<Descriptor>();
            if (!read_in(all, at, *what)) break;
            registry[key] = what;
        }
        known = true;
    }
    void write(const std::wstring& path) {
        std::string all = "BSP1";
        all += (char)sizeof(void*);
        for (const Kept* one : {&parameters, &data}) {
            uint32_t size = (uint32_t)one->bytes.size();
            all += (char)one->how; all += (char)one->code; all.append((char*)&size, 4); all += one->bytes;
        }
        all += (char)(script ? 1 : 0);
        if (script) write_out(all, *script);
        uint32_t count = (uint32_t)registry.size();
        all.append((char*)&count, 4);
        for (auto& [key, what] : registry) { uint32_t size = (uint32_t)key.size(); all.append((char*)&size, 4); all += key; write_out(all, *what); }
        if (FILE* file = path.empty() ? nullptr : _wfopen(path.c_str(), L"wb")) { fwrite(all.data(), 1, all.size(), file); fclose(file); }
    }
};

// ------------------------------------------------------------------------------------------------ running one

std::vector<int> numbers(const std::wstring& text) {
    std::vector<int> out;
    size_t at = 0;
    while (at < text.size()) { size_t next = text.find(L',', at); if (next == std::wstring::npos) next = text.size(); out.push_back(_wtoi(text.substr(at, next - at).c_str())); at = next + 1; }
    return out;
}

DWORD WINAPI stay_over(LPVOID app) {                                        // the plugin's window is over the Skin Maker, but not over other programs
    for (;; Sleep(150)) {
        DWORD front = 0;
        GetWindowThreadProcessId(GetForegroundWindow(), &front);
        bool wanted = front == (DWORD)(UINT_PTR)app || front == GetCurrentProcessId(), is = GetWindowLongW(around, GWL_EXSTYLE) & WS_EX_TOPMOST;
        if (wanted != is) SetWindowPos(around, wanted ? HWND_TOPMOST : HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_ASYNCWINDOWPOS);
    }
}
void CALLBACK opened(HWINEVENTHOOK, DWORD, HWND window, LONG object, LONG child, DWORD, DWORD) {
    static bool told = false;
    if (told || object != OBJID_WINDOW || child || window == around || GetParent(window) != around || !(GetWindowLongW(window, GWL_STYLE) & WS_CAPTION)) return;
    told = true;
    wchar_t title[256] = L"";
    GetWindowTextW(window, title, 256);
    SetForegroundWindow(window);
    say("{\"open\":" + json(utf8(title)) + "}");
}

const char* reason(int16_t error) {
    switch (error) {
    case FULL: case -111: return "memory";
    case -30101: return "mode";
    case -30900: case UNKNOWN: return "needs";                              // (something that only Photoshop has)
    case TOLD: return "said";
    default: return "failed";
    }
}

struct Ended { std::string why; int16_t error; };                           // "" = it was cancelled

int16_t call(Entry entry, int16_t selector, intptr_t* data) {
    int16_t result = OK;
    try { entry(selector, &record, data, &result); }
    catch (const Ended&) { throw; }
    catch (...) { throw Ended{"crashed", selector}; }
    return result;
}

void work(Entry entry, const Found& found, bool ask, Memory& memory) {
    int width = source->width, height = source->height;
    bool chosen = mask != nullptr;
    // A layer that may become see-through, one whose transparency stays, a picture without any: the first that the filter knows.
    // One that says nothing about it is from a time before layers.
    int start = chosen ? 1 : 0;
    picture_case = (int16_t)(1 + start);
    Case how{1, 1, 0, 0};
    if (found.cases) {
        bool any = false;
        for (int which : {4, 6, 1}) {
            const Case& one = found.how[which + start - 1];
            if (!one.in || !one.out) continue;
            picture_case = (int16_t)(which + start);
            how = one;
            any = true;
            break;
        }
        if (!any) throw Ended{"mode", 0};
    }
    bool layer = picture_case == 4 || picture_case == 5, held = picture_case >= 6;
    if (layer && !(how.flags & 2)) {
        bool blank = true;
        for (int y = 0; blank && y < height; y++) { const uint8_t* row = source->row(y); for (int x = 0; x < width; x++) if (row[4 * x + 3]) { blank = false; break; } }
        if (blank) throw Ended{"empty", 0};
    }
    for (int y = 0; y < height; y++) {
        if (layer && (how.flags & 1)) memset(target->row(y), 0, target->row_);
        else memcpy(target->row(y), source->row(y), target->row_);
    }
    if (layer && how.in >= 6 && how.in != 9) {
        zaps = true;
        const int* color = how.in == 10 ? second_color : first_color;
        for (int i = 0; i < 3; i++) zap[PLACE[i]] = (uint8_t)(how.in == 6 ? 0 : how.in == 7 ? 128 : how.in == 8 ? 255 : color[i]);
    }

    static PlatformData platform{around};
    static uint8_t error_text[256]{};
    static Scripting scripting{0, (int16_t)(ask ? 1 : 0), (int16_t)(ask ? 0 : 2), nullptr, &write_procs, &read_procs};
    if (memory.script) scripting.descriptor = describe(copied(memory.script));
    FilterRecord& r = record;
    memset(&r, 0, sizeof r);
    r.abort = test_abort;
    r.progress = progress;
    r.imageSize = r.wholeSize = {(int16_t)height, (int16_t)width};
    r.planes = layer ? 4 : 3;
    r.filterRect = chosen ? selected : Rect16{0, 0, (int16_t)height, (int16_t)width};
    r.background = {(uint16_t)(second_color[0] * 257), (uint16_t)(second_color[1] * 257), (uint16_t)(second_color[2] * 257)};
    r.foreground = {(uint16_t)(first_color[0] * 257), (uint16_t)(first_color[1] * 257), (uint16_t)(first_color[2] * 257)};
    for (int i = 0; i < 3; i++) { r.backColor[i] = (uint8_t)second_color[i]; r.foreColor[i] = (uint8_t)first_color[i]; }
    r.maxSpace = r.bufferSpace = buffer_space();
    r.haveMask = chosen;
    r.autoMask = chosen && !(how.flags & 8);
    r.hostSig = PHOTOSHOP;
    r.host = host_proc;
    r.imageMode = 3;
    r.imageHRes = r.imageVRes = 72 << 16;
    r.monitor = {(int32_t)(2.2 * 65536), 41943, 21627, 19661, 39322, 9830, 3932, 20493, 21561, 65536};
    r.platform = &platform;
    r.buffers = &buffer_procs;
    r.resources = &resource_procs;
    r.processEvent = process_event;
    r.displayPixels = display_pixels;
    r.handles = &handle_procs;
    r.filterCase = picture_case;
    r.dummyPlaneValue = -1;
    r.advance = advance;
    r.supportsAbsolute = 1;
    r.getProperty = get_property;
    r.supportsPadding = 1;
    r.inputPadding = r.outputPadding = r.maskPadding = -3;
    r.samplingSupport = 1;
    r.inputRate = r.maskRate = 1 << 16;
    r.colors = color_services;
    r.images = &image_procs;
    r.properties = &property_procs;
    (layer || held ? r.inLayerPlanes : r.inNonLayerPlanes) = 3;
    r.inTransparencyMask = layer || held;
    r.inColumnBytes = layer || held ? 4 : 3;
    if (held) { r.outNonLayerPlanes = 3; r.outColumnBytes = 3; }
    else { r.outLayerPlanes = r.inLayerPlanes; r.outTransparencyMask = r.inTransparencyMask; r.outNonLayerPlanes = r.inNonLayerPlanes; r.outColumnBytes = r.inColumnBytes; }
    r.absLayerPlanes = r.inLayerPlanes;
    r.absTransparencyMask = r.inTransparencyMask;
    r.absNonLayerPlanes = r.inNonLayerPlanes;
    r.inPlaneBytes = r.outPlaneBytes = 1;
    r.inTileHeight = r.absTileHeight = r.outTileHeight = r.maskTileHeight = (int16_t)std::min(height, 1024);
    r.inTileWidth = r.absTileWidth = r.outTileWidth = r.maskTileWidth = (int16_t)std::min(width, 1024);
    r.scripting = &scripting;
    r.errorString = error_text;
    r.basic = &basic;
    r.depth = 8;
    r.canUseProfiles = 0;

    intptr_t data = 0;
    if (memory.known) { r.parameters = (Handle)bring_back(memory.parameters); data = (intptr_t)bring_back(memory.data); }
    auto check = [&](int16_t result) {
        if (result == OK) return;
        if (result == TOLD) problem = utf8(wide(from_pascal(error_text), CP_ACP));
        throw Ended{result == CANCELLED || result > 0 ? "" : reason(result), result};
    };
    if (ask) check(call(entry, 1, &data));                                  // its window
    r.maxSpace = r.bufferSpace = buffer_space();
    check(call(entry, 2, &data));                                           // how much memory it needs
    check(call(entry, 3, &data));                                           // start
    while (some(r.inRect) || some(r.outRect) || some(r.maskRect)) {
        int16_t error = advance();
        int16_t result = error ? error : call(entry, 4, &data);             // continue
        if (result) { call(entry, 5, &data); check(result); }
    }
    advance();
    check(call(entry, 5, &data));                                           // finish
    if (layer && how.out == 9) for (int y = 0; y < height; y++) { uint8_t* row = target->row(y); for (int x = 0; x < width; x++) row[4 * x + 3] = 255; }
    memory.parameters = keep(r.parameters);
    memory.data = r.parameters || data ? keep((void*)data) : Kept();
    Shared script = description(scripting.descriptor);
    if (script) memory.script = script;
}

int run() {
    std::wstring path = asked[L"file"];
    int bits = 0;
    Listing listing = look(path, bits);
    std::string entry_name = utf8(asked[L"entry"]);
    const Found* found = nullptr;
    for (auto& one : listing.all) if (one.entry == entry_name && (!found || one.name == utf8(asked[L"name"]))) found = &one;
    if (!found) { say("{\"error\":\"none\"}"); return 1; }
    plugin_name = utf8(wide(found->name, CP_ACP));
    while (!plugin_name.empty() && plugin_name.back() == '.') plugin_name.pop_back();
    std::wstring folder = path.substr(0, path.find_last_of(L"\\/"));
    SetDllDirectoryW(folder.c_str());
    SetCurrentDirectoryW(folder.c_str());
    int width = _wtoi(asked[L"width"].c_str()), height = _wtoi(asked[L"height"].c_str());
    auto colour = [&](const wchar_t* name, int* to) { auto n = numbers(asked[name]); for (size_t i = 0; i < 4 && i < n.size(); i++) to[i] = n[i]; };
    colour(L"first", first_color);
    colour(L"second", second_color);
    try {
        source = std::make_unique<Picture>(asked[L"source"], width, height, 4, false);
        target = std::make_unique<Picture>(asked[L"result"], width, height, 4, true);
        auto rect = numbers(asked[L"rect"]);
        if (!asked[L"selection"].empty() && rect.size() == 4) {
            mask = std::make_unique<Picture>(asked[L"selection"], width, height, 1, false);
            selected = {(int16_t)rect[1], (int16_t)rect[0], (int16_t)(rect[1] + rect[3]), (int16_t)(rect[0] + rect[2])};
        }
    } catch (const std::string& why) { say("{\"error\":" + json(why) + "}"); return 1; }

    OleInitialize(nullptr);
    auto at = numbers(asked[L"at"]);
    // (Wine, which does not know the Skin Maker's window, may not be able to draw it as nothing: a dot, then)
    bool wine = _wtoi(asked[L"process"].c_str()) == 0;
    int w = wine ? 1 : 900, h = wine ? 1 : 700, x = at.size() == 2 ? at[0] - w / 2 : 200, y = at.size() == 2 ? at[1] - h / 2 : 200;
    around = CreateWindowExW(WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, L"STATIC", L"BeamSkin Studio", WS_POPUP, x, y, w, h, nullptr, nullptr, GetModuleHandleW(nullptr), nullptr);
    SetLayeredWindowAttributes(around, 0, 0, LWA_ALPHA);
    ShowWindow(around, SW_SHOWNOACTIVATE);
    CreateThread(nullptr, 0, stay_over, (LPVOID)(UINT_PTR)_wtoi(asked[L"process"].c_str()), 0, nullptr);
    SetWinEventHook(EVENT_OBJECT_SHOW, EVENT_OBJECT_SHOW, GetModuleHandleW(nullptr), opened, GetCurrentProcessId(), GetCurrentThreadId(), WINEVENT_INCONTEXT);

    HMODULE library = LoadLibraryExW(path.c_str(), nullptr, LOAD_WITH_ALTERED_SEARCH_PATH);
    if (!library) { DWORD error = GetLastError(); say("{\"error\":" + json(error == 193 ? "bits" : "load") + ",\"number\":" + std::to_string(error) + "}"); return 1; }
    Entry entry = (Entry)GetProcAddress(library, entry_name.c_str());
    if (!entry) { say("{\"error\":\"load\"}"); return 1; }
    bool ask = asked[L"ask"] != L"0";
    Memory memory;
    memory.read(asked[L"memory"]);
    if (!memory.known) ask = true;
    int code = 0;
    try {
        work(entry, *found, ask, memory);
        memory.write(asked[L"memory"]);
        say("{\"done\":true}");
    } catch (const Ended& ended) {
        if (ended.why.empty()) say("{\"done\":false}");
        else { say("{\"error\":" + json(ended.why) + ",\"said\":" + json(problem) + ",\"number\":" + std::to_string(ended.error) + "}"); code = 1; }
    } catch (...) { say("{\"error\":\"crashed\",\"said\":\"\",\"number\":0}"); code = 1; }
    source.reset(); target.reset(); mask.reset();
    fflush(stdout);
    // (plugins that are being unloaded are known to crash)
    TerminateProcess(GetCurrentProcess(), code);
    return code;
}

}

int photoshop(int count, wchar_t** args) {
    if (count >= 3 && !wcscmp(args[2], L"list")) return list();
    for (int i = 3; i < count; i++) {
        std::wstring one = args[i];
        size_t at = one.find(L'=');
        if (at != std::wstring::npos) asked[one.substr(0, at)] = one.substr(at + 1);
    }
    return run();
}
