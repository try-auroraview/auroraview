#include <auroraview.hpp>
#include <chrono>
#include <iostream>
#include <type_traits>

static_assert(!std::is_copy_constructible_v<auroraview::Client>);
static_assert(std::is_nothrow_move_constructible_v<auroraview::Client>);
static_assert(!std::is_copy_constructible_v<auroraview::Operation>);

int main() {
    try {
        auroraview::Client client("{\"content\":{\"kind\":\"assets\",\"value\":" +
            auroraview::quote(AV_FIXTURE) + "},\"visible\":false,\"bindings\":[\"api.echo\",\"api.fail\"],"
            "\"events\":[\"client.result\",\"client.error\",\"client.notice\"]}");
        const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(30);
        bool result = false, rejected = false, notice = false;
        while (std::chrono::steady_clock::now() < deadline && !(result && rejected && notice)) {
            auto event = client.poll(100);
            if (!event) continue;
            if (event->kind == AV_CALL && event->name == "api.echo") client.resolve(event->id, event->json).wait();
            else if (event->kind == AV_CALL) client.reject(event->id, "EXPECTED", "test rejection").wait();
            else if (event->name == "client.result") {
                result = event->json.find("native round trip") != std::string::npos;
                client.emit("host.notice", "{\"seen\":true}").wait();
            } else if (event->name == "client.error") rejected = event->json.find("EXPECTED") != std::string::npos;
            else if (event->name == "client.notice") notice = event->json == "{\"seen\":true}";
        }
        client.close();
        if (!(result && rejected && notice)) throw std::runtime_error("Native bridge round trip timed out");
        std::cout << "C++ native RPC, rejection and events passed\n";
        return 0;
    } catch (const std::exception& error) { std::cerr << error.what() << '\n'; return 1; }
}
