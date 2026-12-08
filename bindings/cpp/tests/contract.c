#include <auroraview.h>
#include <stddef.h>
#include <stdio.h>

int main(void) {
    av_event event = {0};
    av_handle handle = 99;
    if (av_abi_version() != 1) return 1;
    if (av_client_release(UINT64_MAX) != AV_INVALID_HANDLE) return 2;
    if (av_client_create("{}", &handle) != AV_INVALID_ARGUMENT || handle != 0) return 3;
    if (!av_last_error()[0]) return 4;
    if (av_client_poll(UINT64_MAX, 0, &event) != AV_INVALID_HANDLE) return 5;
    av_event_free(&event);
    av_event_free(&event);
    puts("C ABI contracts passed");
    return 0;
}
