#ifndef AURORAVIEW_H
#define AURORAVIEW_H

#include <stdint.h>

#if defined(_WIN32)
#define AV_API __declspec(dllimport)
#else
#define AV_API
#endif

#ifdef __cplusplus
extern "C" {
#endif

/* Version 1: UTF-8 strings, JSON payloads, opaque non-recycled tokens.
 * Calls are thread-safe; no native surface crosses the owner-thread boundary.
 * Each failed call supplies a borrowed, thread-local av_last_error message.
 */
typedef uint64_t av_handle;
typedef enum av_status {
    AV_OK = 0,
    AV_INVALID_ARGUMENT = 1,
    AV_INVALID_HANDLE = 2,
    AV_TIMEOUT = 3,
    AV_CLOSED = 4,
    AV_BUSY = 5,
    AV_CANCELLED = 6,
    AV_UNSUPPORTED = 7,
    AV_RUNTIME_ERROR = 8,
    AV_OWNER_THREAD = 9
} av_status;

typedef enum av_event_kind {
    AV_CALL = 1,
    AV_EVENT = 2,
    AV_OVERFLOW = 3
} av_event_kind;

typedef struct av_event {
    uint32_t kind;
    uint64_t id;
    char *name;
    char *json;
} av_event;

AV_API uint32_t av_abi_version(void);
/* Additive v1 capability discovery. A missing export means no optional
 * features. This query creates no window, event loop or WebView. */
#define AV_FEATURE_FIXED_ASSETS 1u
AV_API uint32_t av_client_features(void);
AV_API const char *av_last_error(void);
/* Windows standalone runner. Always sets *out to zero on failure. */
AV_API av_status av_client_create(const char *config_json, av_handle *out);
/* Admission returns an operation token, not native completion. */
AV_API av_status av_client_request(av_handle client, const char *request_json, av_handle *out);
/* wait consumes a token, including on timeout; timeout does not cancel work. */
AV_API av_status av_operation_wait(av_handle operation, uint32_t timeout_ms);
/* Cancellation succeeds only before the owner starts this command. */
AV_API av_status av_operation_cancel(av_handle operation);
/* Releasing observation does not cancel work. */
AV_API av_status av_operation_release(av_handle operation);
/* One consumer per client. Free a successful event before reusing its storage. */
AV_API av_status av_client_poll(av_handle client, uint32_t timeout_ms, av_event *out);
/* Safe for a zeroed/freed event, or a null pointer. */
AV_API void av_event_free(av_event *event);
/* Close admission, destroy the native view on its owner, and join the runner. */
AV_API av_status av_client_release(av_handle client);

#ifdef __cplusplus
}
#endif
#endif
