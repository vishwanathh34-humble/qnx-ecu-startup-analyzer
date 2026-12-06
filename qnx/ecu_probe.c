#define _POSIX_C_SOURCE 200809L
#include "diag_routes.h"
#include <errno.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#ifdef __QNXNTO__
#include <sys/slog2.h>
static slog2_buffer_t milestones;

static int open_log(void) {
    slog2_buffer_set_config_t config = {0};
    config.num_buffers = 1;
    config.buffer_set_name = "ecu_startup";
    config.verbosity_level = SLOG2_INFO;
    config.buffer_config[0].buffer_name = "milestones";
    config.buffer_config[0].num_pages = 1;
    return slog2_register(&config, &milestones, 0);
}

static int emit(uint16_t code, const char *message) {
    return slog2c(milestones, code, SLOG2_INFO, message);
}

#else
/* Host replay exercises the same workload; its output carries a fixture label. */
static int open_log(void) {
    return puts("# Synthetic ECU startup fixture") == EOF ? -1 : 0;
}

static int emit(uint16_t code, const char *message) {
    struct timespec stamp;
    if (clock_gettime(CLOCK_MONOTONIC, &stamp) == -1) return -1;
    if (printf("%lld.%03ld ecu_startup.%ld milestones %u %s\n",
               (long long)stamp.tv_sec, stamp.tv_nsec / 1000000L, (long)getpid(),
               (unsigned)code, message) < 0) return -1;
    return fflush(stdout);
}

#endif

static int emit_checked_ready(uint32_t digest, const struct timespec *early_origin) {
    char message[112];
    int used = snprintf(message, sizeof message, "diagnostics ready checks=32769 digest=%08" PRIx32, digest);
    if (early_origin != NULL) {
        struct timespec done;
        if (clock_gettime(CLOCK_MONOTONIC, &done) == -1) return -1;
        int64_t ns = (int64_t)(done.tv_sec - early_origin->tv_sec) * INT64_C(1000000000)
                     + done.tv_nsec - early_origin->tv_nsec;
        snprintf(message + used, sizeof message - (size_t)used, " work_complete_us=%" PRId64,
                 ns / INT64_C(1000));
    }
#ifdef __QNXNTO__
    return slog2f(milestones, 121, SLOG2_INFO, "%s", message);
#else
    return emit(121, message);
#endif
}

struct milestone {
    int offset_ms;
    uint16_t code;
    const char *label;
};

/* Sleep until a milestone, using one monotonic origin to avoid cumulative drift. */
static int wait_until(struct timespec origin, int offset_ms) {
    struct timespec deadline = origin;
    deadline.tv_nsec += (long)(offset_ms % 1000) * 1000000L;
    deadline.tv_sec += offset_ms / 1000 + deadline.tv_nsec / 1000000000L;
    deadline.tv_nsec %= 1000000000L;
    for (;;) {
        struct timespec now;
        if (clock_gettime(CLOCK_MONOTONIC, &now) == -1) return -1;
        if (now.tv_sec > deadline.tv_sec ||
            (now.tv_sec == deadline.tv_sec && now.tv_nsec >= deadline.tv_nsec)) return 0;
        struct timespec left = {deadline.tv_sec - now.tv_sec, deadline.tv_nsec - now.tv_nsec};
        if (left.tv_nsec < 0) {
            --left.tv_sec;
            left.tv_nsec += 1000000000L;
        }
        if (nanosleep(&left, NULL) == -1 && errno != EINTR) return -1;
    }
}

/* The original comparison models a scheduled release at 135 ms. The early
 * variant can run at the anchor because its route inputs are local constants. */
static int diagnostic_run(int indexed, int scheduled_launch) {
    struct timespec origin;
    uint32_t digest;
    if (open_log() == -1 || clock_gettime(CLOCK_MONOTONIC, &origin) == -1 ||
        emit(100, "integration start") == -1 ||
        (scheduled_launch && wait_until(origin, 135) == -1) ||
        emit(120, "diagnostics start") == -1 ||
        validate_diag_routes(indexed, &digest) == -1) {
        perror("diagnostic routing validation");
        return 1;
    }
    if (emit_checked_ready(digest, scheduled_launch ? NULL : &origin) == -1) {
        perror("diagnostic ready marker");
        return 1;
    }
    return 0;
}

int main(int argc, char **argv) {
    if (argc == 2 && strcmp(argv[1], "diag-scan") == 0) return diagnostic_run(0, 1);
    if (argc == 2 && strcmp(argv[1], "diag-index") == 0) return diagnostic_run(1, 1);
    if (argc == 2 && strcmp(argv[1], "diag-early-index") == 0) return diagnostic_run(1, 0);
    if (argc != 2 || (strcmp(argv[1], "baseline") && strcmp(argv[1], "regression"))) {
        fprintf(stderr, "Usage: ecu-probe baseline|regression|diag-scan|diag-index|diag-early-index\n");
        return 2;
    }
    int late = strcmp(argv[1], "regression") == 0;
    const struct milestone common[] = {
        {20, 110, "CAN manager start"}, {60, 130, "cluster start"},
        {110, 111, "CAN manager ready"}, {late ? 135 : 120, 120, "diagnostics start"}
    };
    const struct milestone diag = {late ? 410 : 210, 121, "diagnostics ready"};
    const struct milestone cluster = {360, 131, "cluster ready"};
    const struct milestone finish[] = {late ? cluster : diag, late ? diag : cluster};
    struct timespec origin;

    if (open_log() == -1 || clock_gettime(CLOCK_MONOTONIC, &origin) == -1 ||
        emit(100, "integration start") == -1) {
        perror("ecu-probe initialize");
        return 1;
    }
    const struct milestone *groups[] = {common, finish};
    const size_t counts[] = {sizeof common / sizeof common[0], sizeof finish / sizeof finish[0]};
    for (size_t group = 0; group < sizeof groups / sizeof groups[0]; ++group) {
        for (size_t i = 0; i < counts[group]; ++i) {
            const struct milestone *event = &groups[group][i];
            if (wait_until(origin, event->offset_ms) == -1 || emit(event->code, event->label) == -1) {
                perror("ecu-probe milestone");
                return 1;
            }
        }
    }
    return 0;
}
