#include "diag_routes.h"
#include <errno.h>
#include <stddef.h>
#include <stdlib.h>

enum { ROUTE_COUNT = 32768, ID_COUNT = 65536 };

struct route {
    uint16_t id;
    uint16_t handler;
};

/* Multiplication by an odd number permutes the 16-bit identifier space. */
static uint16_t identifier(unsigned ordinal) {
    return (uint16_t)(ordinal * 40503u + 17u);
}

static uint16_t expected_handler(unsigned ordinal) {
    return (uint16_t)(1u + ordinal % 251u);
}

static uint16_t scan(const struct route *routes, uint16_t id) {
    for (unsigned i = 0; i < ROUTE_COUNT; ++i) {
        if (routes[i].id == id) return routes[i].handler;
    }
    return 0;
}

int validate_diag_routes(int indexed, uint32_t *digest) {
    struct route *routes = malloc(ROUTE_COUNT * sizeof *routes);
    uint16_t *by_id = indexed ? calloc(ID_COUNT, sizeof *by_id) : NULL;
    if (!routes || (indexed && !by_id)) {
        free(routes);
        free(by_id);
        errno = ENOMEM;
        return -1;
    }

    for (unsigned i = 0; i < ROUTE_COUNT; ++i) {
        routes[i].id = identifier(i);
        routes[i].handler = expected_handler(i);
    }
    if (indexed) {
        for (unsigned i = 0; i < ROUTE_COUNT; ++i) {
            by_id[routes[i].id] = routes[i].handler;
        }
    }

    int ok = 1;
    uint32_t result = UINT32_C(2166136261);
    /* Validate every registered route, plus an absent one, in reverse order. */
    for (unsigned query = ROUTE_COUNT + 1; query > 0; --query) {
        unsigned ordinal = query - 1;
        uint16_t id = identifier(ordinal);
        uint16_t expected = ordinal < ROUTE_COUNT ? expected_handler(ordinal) : 0;
        uint16_t actual = indexed ? by_id[id] : scan(routes, id);
        if (actual != expected) {
            ok = 0;
            break;
        }
        result = (result ^ id) * UINT32_C(16777619);
        result = (result ^ actual) * UINT32_C(16777619);
    }
    free(routes);
    free(by_id);
    if (!ok) {
        errno = EINVAL;
        return -1;
    }
    *digest = result;
    return 0;
}
