#ifndef JIN_ENGINE_H
#define JIN_ENGINE_H

#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

// Only cancel may run concurrently with another engine call.
void jin_cancel(void);
char *jin_generate(const char *path, const char *system, const char *prompt,
                   float temperature, int *success);
void jin_free(char *result);

#ifdef __cplusplus
}
#endif

#endif
