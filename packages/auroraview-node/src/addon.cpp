#include <node_api.h>
#include <auroraview.h>
#include <atomic>
#include <cstdio>
#include <functional>
#include <memory>
#include <stdexcept>
#include <string>
#include <thread>
#include <utility>

namespace {
const napi_type_tag client_tag{0xd1a1a5213ad741a2, 0xb0e20b8b49a73985};

void check(napi_status status) {
    if (status != napi_ok) throw std::runtime_error("Node-API operation failed");
}

struct NativeError : std::runtime_error {
    av_status status;
    explicit NativeError(av_status value) : std::runtime_error(av_last_error()), status(value) {}
};

void native_check(av_status status) {
    if (status != AV_OK) throw NativeError(status);
}

std::string string_value(napi_env env, napi_value value) {
    size_t length = 0;
    check(napi_get_value_string_utf8(env, value, nullptr, 0, &length));
    std::string result(length + 1, '\0');
    check(napi_get_value_string_utf8(env, value, result.data(), result.size(), &length));
    result.resize(length);
    if (result.find('\0') != std::string::npos) throw std::runtime_error("Embedded NUL in string");
    return result;
}

napi_value js_string(napi_env env, const std::string& value) {
    napi_value result;
    check(napi_create_string_utf8(env, value.data(), value.size(), &result));
    return result;
}

struct EventData {
    uint32_t kind;
    uint64_t id;
    std::string name;
    std::string json;
};

void deliver(napi_env env, napi_value callback, void*, void* raw) {
    std::unique_ptr<EventData> data(static_cast<EventData*>(raw));
    if (!env || !callback) return;
    try {
        napi_value event, kind, receiver, ignored;
        check(napi_create_object(env, &event));
        check(napi_create_uint32(env, data->kind, &kind));
        check(napi_set_named_property(env, event, "kind", kind));
        check(napi_set_named_property(env, event, "id", js_string(env, std::to_string(data->id))));
        check(napi_set_named_property(env, event, "name", js_string(env, data->name)));
        check(napi_set_named_property(env, event, "json", js_string(env, data->json)));
        check(napi_get_undefined(env, &receiver));
        // Preserve a JS callback exception for Node's normal exception handling.
        napi_call_function(env, receiver, callback, 1, &event, &ignored);
    } catch (const std::exception& error) {
        napi_throw_error(env, nullptr, error.what());
    }
}

struct State {
    std::atomic<av_handle> handle{0};
    std::atomic<bool> stopping{false};
    std::atomic<bool> released{false};
    napi_threadsafe_function events = nullptr;
    std::thread reader;

    ~State() { stop(); }

    void release_events(napi_threadsafe_function_release_mode mode) {
        if (events && !released.exchange(true)) napi_release_threadsafe_function(events, mode);
    }

    void stop() {
        if (stopping.exchange(true)) return;
        // Abort before joining: a full TSFN queue must not deadlock environment cleanup.
        release_events(napi_tsfn_abort);
        const auto token = handle.exchange(0);
        if (token) av_client_release(token);
        if (reader.joinable()) reader.join();
    }

    void start(napi_env env, napi_value callback) {
        auto name = js_string(env, "AuroraView events");
        // Separate references belong to the JS owner and the polling thread.
        check(napi_create_threadsafe_function(env, callback, nullptr, name, 256, 2,
            nullptr, nullptr, nullptr, deliver, &events));
        try { reader = std::thread([this] {
            while (!stopping.load()) {
                av_event event{};
                const auto status = av_client_poll(handle.load(), 100, &event);
                if (status == AV_TIMEOUT) continue;
                std::unique_ptr<EventData> data;
                if (status == AV_OK) {
                    data = std::make_unique<EventData>(EventData{event.kind, event.id, event.name, event.json});
                    av_event_free(&event);
                } else {
                    data = std::make_unique<EventData>(EventData{4, 0, "close", "null"});
                }
                if (stopping.load()) break;
                if (napi_call_threadsafe_function(events, data.get(), napi_tsfn_blocking) != napi_ok) break;
                data.release();
                if (status != AV_OK) break;
            }
            napi_release_threadsafe_function(events, napi_tsfn_release);
        }); } catch (...) {
            napi_release_threadsafe_function(events, napi_tsfn_release);
            throw;
        }
    }
};

struct Binding {
    std::shared_ptr<State> state;
    bool environment_closing = false;
};

void cleanup(void* raw) {
    auto* binding = static_cast<Binding*>(raw);
    binding->environment_closing = true;
    binding->state->stop();
}

void finalize(napi_env env, void* raw, void*) {
    std::unique_ptr<Binding> binding(static_cast<Binding*>(raw));
    if (!binding->environment_closing) napi_remove_env_cleanup_hook(env, cleanup, binding.get());
}

std::shared_ptr<State> unwrap(napi_env env, napi_value value) {
    bool matches = false;
    check(napi_check_object_type_tag(env, value, &client_tag, &matches));
    if (!matches) throw std::runtime_error("Expected an AuroraView client");
    void* raw = nullptr;
    check(napi_unwrap(env, value, &raw));
    return static_cast<Binding*>(raw)->state;
}

struct Work {
    napi_env env;
    napi_async_work work = nullptr;
    napi_deferred deferred = nullptr;
    napi_ref reference = nullptr;
    std::shared_ptr<State> state;
    std::string input;
    std::string error;
    av_status status = AV_OK;
    uint32_t timeout = 30000;
    bool create = false;
    ~Work() {
        if (reference) napi_delete_reference(env, reference);
        if (work) napi_delete_async_work(env, work);
    }
};

void execute(napi_env, void* raw) {
    auto& work = *static_cast<Work*>(raw);
    try {
        if (work.create) {
            if (av_abi_version() != 1) throw std::runtime_error("Unsupported AuroraView ABI");
            work.state = std::make_shared<State>();
            av_handle token = 0;
            native_check(av_client_create(work.input.c_str(), &token));
            work.state->handle.store(token);
        } else {
            av_handle operation = 0;
            native_check(av_client_request(work.state->handle.load(), work.input.c_str(), &operation));
            native_check(av_operation_wait(operation, work.timeout));
        }
    } catch (const NativeError& error) {
        work.status = error.status;
        work.error = error.what();
    } catch (const std::exception& error) {
        work.status = AV_RUNTIME_ERROR;
        work.error = error.what();
    }
}

void complete(napi_env env, napi_status status, void* raw) {
    std::unique_ptr<Work> work(static_cast<Work*>(raw));
    try {
        if (status != napi_ok) throw std::runtime_error("Native operation was cancelled during shutdown");
        if (!work->error.empty()) throw std::runtime_error(work->error);
        napi_value result;
        check(napi_get_undefined(env, &result));
        if (work->create) {
            napi_value callback;
            check(napi_get_reference_value(env, work->reference, &callback));
            check(napi_create_object(env, &result));
            auto binding = std::make_unique<Binding>(Binding{work->state});
            check(napi_type_tag_object(env, result, &client_tag));
            check(napi_wrap(env, result, binding.get(), finalize, nullptr, nullptr));
            // From here the object finalizer owns the binding.
            auto* attached = binding.release();
            check(napi_add_env_cleanup_hook(env, cleanup, attached));
            work->state->start(env, callback);
        }
        check(napi_resolve_deferred(env, work->deferred, result));
    } catch (const std::exception& error) {
        napi_value js_error, code, text;
        char error_code[24];
        std::snprintf(error_code, sizeof(error_code), "AV_%d", static_cast<int>(work->status));
        const char* message = work->error.empty() ? error.what() : work->error.c_str();
        if (napi_create_string_utf8(env, error_code, NAPI_AUTO_LENGTH, &code) == napi_ok &&
            napi_create_string_utf8(env, message, NAPI_AUTO_LENGTH, &text) == napi_ok &&
            napi_create_error(env, code, text, &js_error) == napi_ok) {
            napi_reject_deferred(env, work->deferred, js_error);
        }
    }
}

napi_value queue(napi_env env, std::unique_ptr<Work> work) {
    napi_value promise;
    check(napi_create_promise(env, &work->deferred, &promise));
    auto name = js_string(env, "AuroraView command");
    check(napi_create_async_work(env, nullptr, name, execute, complete, work.get(), &work->work));
    check(napi_queue_async_work(env, work->work));
    work.release();
    return promise;
}

napi_value create(napi_env env, napi_callback_info info) {
    try {
        napi_value args[2]; size_t count = 2;
        check(napi_get_cb_info(env, info, &count, args, nullptr, nullptr));
        if (count != 2) throw std::runtime_error("create requires config JSON and an event callback");
        napi_valuetype type;
        check(napi_typeof(env, args[1], &type));
        if (type != napi_function) throw std::runtime_error("Event callback must be a function");
        auto work = std::make_unique<Work>();
        work->env = env; work->create = true; work->input = string_value(env, args[0]);
        check(napi_create_reference(env, args[1], 1, &work->reference));
        return queue(env, std::move(work));
    } catch (const std::exception& error) { napi_throw_error(env, nullptr, error.what()); return nullptr; }
}

napi_value request(napi_env env, napi_callback_info info) {
    try {
        napi_value args[3]; size_t count = 3;
        check(napi_get_cb_info(env, info, &count, args, nullptr, nullptr));
        if (count < 2) throw std::runtime_error("request requires a client and command JSON");
        auto work = std::make_unique<Work>();
        work->env = env; work->state = unwrap(env, args[0]); work->input = string_value(env, args[1]);
        if (count == 3) check(napi_get_value_uint32(env, args[2], &work->timeout));
        check(napi_create_reference(env, args[0], 1, &work->reference));
        return queue(env, std::move(work));
    } catch (const std::exception& error) { napi_throw_error(env, nullptr, error.what()); return nullptr; }
}

napi_value release(napi_env env, napi_callback_info info) {
    try {
        napi_value arg, result; size_t count = 1;
        check(napi_get_cb_info(env, info, &count, &arg, nullptr, nullptr));
        if (count != 1) throw std::runtime_error("release requires a client");
        unwrap(env, arg)->stop();
        check(napi_get_undefined(env, &result)); return result;
    } catch (const std::exception& error) { napi_throw_error(env, nullptr, error.what()); return nullptr; }
}
} // namespace

NAPI_MODULE_INIT() {
    const napi_property_descriptor properties[] = {
        {"create", nullptr, create, nullptr, nullptr, nullptr, napi_default, nullptr},
        {"request", nullptr, request, nullptr, nullptr, nullptr, napi_default, nullptr},
        {"release", nullptr, release, nullptr, nullptr, nullptr, napi_default, nullptr},
    };
    if (napi_define_properties(env, exports, 3, properties) != napi_ok) return nullptr;
    return exports;
}
