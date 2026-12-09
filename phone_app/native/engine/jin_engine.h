#ifndef JIN_ENGINE_H
#define JIN_ENGINE_H

#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

// Only cancel may run concurrently with another engine call.
void jin_cancel(void);
typedef struct {
    const char *content;
    int is_assistant;
} jin_chat_turn;

typedef void (*jin_token_callback)(void *context, const char *bytes, size_t count);

// success is 0 for an error, 1 for a complete reply, or 2 for the token limit.
char *jin_generate(const char *path, const char *system, const char *prompt,
                   const jin_chat_turn *history, size_t history_count, const char *assistant_prefix, float temperature, int max_tokens, int *success, jin_token_callback callback, void *callback_context);
void jin_free(char *result);

#ifdef __cplusplus
}
#endif

#endif
