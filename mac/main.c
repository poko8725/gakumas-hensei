/* .app の入り口。同梱の Python で mac/launch.py を動かすだけ。 */
#include <limits.h>
#include <mach-o/dyld.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

int main(int argc, char **argv) {
    char raw[PATH_MAX], self[PATH_MAX], py[PATH_MAX], script[PATH_MAX];
    uint32_t size = sizeof raw;
    if (_NSGetExecutablePath(raw, &size) || !realpath(raw, self)) return 1;
    for (int i = 0; i < 2; i++) *strrchr(self, '/') = 0;        /* …/Contents */
    if (snprintf(py, sizeof py, "%s/Resources/python/bin/python3", self) >= (int)sizeof py) return 1;
    if (snprintf(script, sizeof script, "%s/Resources/app/mac/launch.py", self) >= (int)sizeof script) return 1;
    char **a = calloc(argc + 4, sizeof *a);
    if (!a) return 1;
    a[0] = py; a[1] = "-I"; a[2] = "-B"; a[3] = script;
    for (int i = 1; i < argc; i++) a[i + 3] = argv[i];
    execv(py, a);
    perror("python");
    return 1;
}
