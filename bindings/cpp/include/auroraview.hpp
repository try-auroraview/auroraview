#pragma once

#include <auroraview.h>
#include <chrono>
#include <cstdint>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>

namespace auroraview {

class Error : public std::runtime_error {
public:
    const av_status status;
    explicit Error(av_status value) : std::runtime_error(av_last_error()), status(value) {}
};

inline void check(av_status status) {
    if (status != AV_OK) throw Error(status);
}

inline std::string quote(std::string_view value) {
    constexpr char hex[] = "0123456789abcdef";
    std::string out = "\"";
    for (unsigned char c : value) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c < 0x20) { out += "\\u00"; out += hex[c >> 4]; out += hex[c & 15]; }
        else out += static_cast<char>(c);
    }
    return out + '"';
}

class Operation {
    av_handle handle_ = 0;
public:
    explicit Operation(av_handle handle) : handle_(handle) {}
    Operation(const Operation&) = delete;
    Operation& operator=(const Operation&) = delete;
    Operation(Operation&& other) noexcept : handle_(std::exchange(other.handle_, 0)) {}
    Operation& operator=(Operation&& other) noexcept {
        if (this != &other) { release(); handle_ = std::exchange(other.handle_, 0); }
        return *this;
    }
    ~Operation() { release(); }
    void wait(uint32_t timeout_ms = 30000) { check(av_operation_wait(std::exchange(handle_, 0), timeout_ms)); }
    bool cancel() {
        const auto status = av_operation_cancel(handle_);
        if (status == AV_CANCELLED) return false;
        check(status);
        return true;
    }
    void release() noexcept { if (handle_) { av_operation_release(handle_); handle_ = 0; } }
};

struct Event {
    av_event_kind kind;
    uint64_t id;
    std::string name;
    std::string json;
};

class Client {
    av_handle handle_ = 0;
public:
    explicit Client(const std::string& config_json) {
        if (av_abi_version() != 1) throw std::runtime_error("Unsupported AuroraView ABI");
        check(av_client_create(config_json.c_str(), &handle_));
    }
    Client(const Client&) = delete;
    Client& operator=(const Client&) = delete;
    Client(Client&& other) noexcept : handle_(std::exchange(other.handle_, 0)) {}
    Client& operator=(Client&& other) noexcept {
        if (this != &other) { close(); handle_ = std::exchange(other.handle_, 0); }
        return *this;
    }
    ~Client() { close(); }
    Operation request(const std::string& json) {
        av_handle operation = 0;
        check(av_client_request(handle_, json.c_str(), &operation));
        return Operation(operation);
    }
    Operation navigate(std::string_view url) {
        return request("{\"command\":\"navigate\",\"url\":" + quote(url) + "}");
    }
    Operation load_html(std::string_view html) {
        return request("{\"command\":\"load_html\",\"html\":" + quote(html) + "}");
    }
    Operation emit(std::string_view name, std::string_view json = "null") {
        return request("{\"command\":\"emit\",\"event\":" + quote(name) + ",\"data\":" + std::string(json) + "}");
    }
    Operation bind(std::string_view name) {
        return request("{\"command\":\"bind\",\"method\":" + quote(name) + "}");
    }
    Operation subscribe(std::string_view name) {
        return request("{\"command\":\"on\",\"event\":" + quote(name) + "}");
    }
    Operation resolve(uint64_t id, std::string_view json) {
        return request("{\"command\":\"resolve\",\"id\":" + std::to_string(id) + ",\"value\":" + std::string(json) + "}");
    }
    Operation reject(uint64_t id, std::string_view code, std::string_view message) {
        return request("{\"command\":\"reject\",\"id\":" + std::to_string(id) + ",\"code\":" + quote(code) + ",\"message\":" + quote(message) + "}");
    }
    std::optional<Event> poll(uint32_t timeout_ms = 0) {
        av_event native{};
        const auto status = av_client_poll(handle_, timeout_ms, &native);
        if (status == AV_TIMEOUT) return std::nullopt;
        check(status);
        struct Guard { av_event* value; ~Guard() { av_event_free(value); } } guard{&native};
        return Event{static_cast<av_event_kind>(native.kind), native.id, native.name, native.json};
    }
    void close() noexcept { if (handle_) { av_client_release(handle_); handle_ = 0; } }
};

} // namespace auroraview
